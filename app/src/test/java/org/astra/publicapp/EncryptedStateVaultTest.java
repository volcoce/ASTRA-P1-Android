package org.astra.publicapp;

import static org.junit.Assert.*;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.junit.Test;

/** Real JVM AES-GCM; fake atomic persistence and process epochs for fault injection. */
public final class EncryptedStateVaultTest {
    private static byte[] bytes(String value) { return value.getBytes(StandardCharsets.UTF_8); }
    private static final byte[] ORIGINAL = bytes("{\"profile\":{\"date\":\"2000-01-02\",\"timeKnown\":false},\"journal\":{\"2000-01-03\":{\"note\":\"Synthetic journal\"}},\"journalDrafts\":{\"2000-01-04\":{\"note\":\"Draft\"}},\"calendarEvents\":[{\"title\":\"Fixture\"}],\"appearance\":\"dark\"}");
    private static final byte[] NEXT = bytes("{\"journal\":{},\"journalDrafts\":{},\"calendarEvents\":[]}");

    private static final class Store implements EncryptedStateVault.BlobStore {
        byte[] data;
        boolean failWrite, failRead, dropWrite;
        int writes;
        public byte[] read() throws IOException {
            if (failRead) throw new IOException("read interrupted");
            return data == null ? null : data.clone();
        }
        public void write(byte[] envelope) throws IOException {
            if (failWrite) throw new IOException("write interrupted");
            writes++;
            if (!dropWrite) data = envelope.clone();
        }
    }

    private static final class Keys implements EncryptedStateVault.KeySource {
        SecretKey key;
        boolean unavailable;
        int creations;
        public SecretKey get(boolean allowCreate) throws GeneralSecurityException {
            if (unavailable || (key == null && !allowCreate))
                throw new GeneralSecurityException("key unavailable");
            if (key == null) {
                key = new SecretKeySpec(new byte[32], "AES");
                creations++;
            }
            return key;
        }
    }

    private final Store store = new Store();
    private final Keys keys = new Keys();
    private EncryptedStateVault process(int number) {
        byte[] epoch = new byte[16]; Arrays.fill(epoch,(byte)number);
        return new EncryptedStateVault(keys, store, epoch);
    }
    private final EncryptedStateVault vault = process(1);

    @Test public void exactMigrationAndIndependentProcessConfirmation() throws Exception {
        EncryptedStateVault.Record pending=vault.open(ORIGINAL,false,null);
        assertTrue(pending.pending());
        assertTrue(pending.hasMigration());
        assertArrayEquals(ORIGINAL,pending.bytes());
        assertFalse(new String(store.data, StandardCharsets.ISO_8859_1).contains("Synthetic journal"));
        assertTrue(vault.open(null,true,NEXT).pending()); // Reload is not process death.
        assertEquals(1,store.writes);
        assertThrows(IOException.class,()->vault.replace(ORIGINAL,NEXT));
        EncryptedStateVault.Record ready=process(2).open(null,true,NEXT);
        assertFalse(ready.pending());
        assertNotEquals(pending.revision(),ready.revision());
        assertArrayEquals(ORIGINAL,ready.bytes());
        assertEquals(1,keys.creations);
        assertEquals(2,store.writes);
    }

    @Test public void interruptedWritePreservesNoCommittedState() throws Exception {
        store.failWrite=true;
        assertThrows(IOException.class,()->vault.open(ORIGINAL,false,null));
        assertNull(store.data);
        store.failWrite=false;
        assertTrue(vault.open(ORIGINAL,false,null).pending());
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void droppedWriteCannotAuthorizeCleanup() throws Exception {
        store.dropWrite=true;
        assertThrows(IOException.class,()->vault.open(ORIGINAL,false,null));
        assertNull(vault.load());
    }

    @Test public void resurrectedLegacyRearmsAndSameProcessRetryDoesNotRewrite() throws Exception {
        vault.open(ORIGINAL,false,null);
        byte[] first=store.data.clone();
        assertTrue(vault.open(ORIGINAL,true,null).pending());
        assertArrayEquals(first,store.data);
        EncryptedStateVault second=process(2);
        assertTrue(second.open(ORIGINAL,false,null).pending());
        assertTrue(second.open(null,true,NEXT).pending());
        assertThrows(IOException.class,()->second.replace(ORIGINAL,NEXT));
        assertFalse(process(3).open(null,false,NEXT).pending());
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void divergentLegacyNeverDiscardsEitherCopy() throws Exception {
        vault.open(ORIGINAL,false,null);
        byte[] before=store.data.clone();
        assertThrows(IOException.class,()->process(2).open(NEXT,true,null));
        assertArrayEquals(before,store.data);
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void knownStaleLegacyAfterLaterSaveNeverReplacesLatestState() throws Exception {
        vault.open(ORIGINAL,false,null);
        EncryptedStateVault second=process(2);
        EncryptedStateVault.Record ready=second.open(null,true,NEXT);
        second.replaceRecord(ready,NEXT);
        EncryptedStateVault third=process(3);
        EncryptedStateVault.Record pending=third.open(ORIGINAL,false,null);
        assertTrue(pending.pending());
        assertArrayEquals(NEXT,pending.bytes());
        assertThrows(IOException.class,()->third.replace(NEXT,ORIGINAL));
        assertFalse(process(4).open(null,true,ORIGINAL).pending());
        assertArrayEquals(NEXT,vault.load());
    }

    @Test public void droppedConfirmationAndStaleRecordFailClosed() throws Exception {
        EncryptedStateVault.Record pending=vault.open(ORIGINAL,false,null);
        byte[] first=store.data.clone();
        store.dropWrite=true;
        assertThrows(IOException.class,()->process(2).open(null,true,NEXT));
        assertArrayEquals(first,store.data);
        store.dropWrite=false;
        EncryptedStateVault second=process(2);
        assertFalse(second.open(null,true,NEXT).pending());
        assertThrows(IOException.class,()->second.replaceRecord(pending,NEXT));
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void ownedMarkerWithoutVaultCannotCreateLegacyOrDefault() throws Exception {
        assertThrows(IOException.class,()->vault.open(ORIGINAL,true,null));
        assertThrows(IOException.class,()->vault.open(null,true,NEXT));
        assertEquals(0,keys.creations);
        assertNull(store.data);
    }

    @Test public void nativeOnlyDoesNotTrustEvenIdenticalUnexpectedLegacy() throws Exception {
        assertFalse(vault.open(null,false,ORIGINAL).pending());
        assertFalse(vault.loadRecord().hasMigration());
        byte[] first=store.data.clone();
        assertThrows(IOException.class,()->vault.open(ORIGINAL,true,null));
        assertArrayEquals(first,store.data);
    }

    @Test public void missingKeyDoesNotGenerateReplacement() throws Exception {
        vault.open(ORIGINAL,false,null);
        keys.key=null;
        assertThrows(GeneralSecurityException.class,vault::load);
        assertThrows(GeneralSecurityException.class,()->vault.replace(ORIGINAL,NEXT));
        assertThrows(GeneralSecurityException.class,()->vault.open(ORIGINAL,false,null));
        assertEquals(1,keys.creations);
        assertEquals(1,store.writes);
    }

    @Test public void tamperedCiphertextFailsClosed() throws Exception {
        vault.open(ORIGINAL,false,null);
        store.data[30]^=1; // Inside the encrypted metadata, not just snapshot bytes.
        byte[] damaged=store.data.clone();
        assertThrows(GeneralSecurityException.class,vault::load);
        assertThrows(GeneralSecurityException.class,()->vault.open(ORIGINAL,false,null));
        assertArrayEquals(damaged,store.data);
    }

    @Test public void unknownVersionAndTruncationFailClosed() throws Exception {
        vault.replace(null,ORIGINAL);
        byte[] valid=store.data.clone();
        store.data[6]=3;
        assertThrows(IOException.class,vault::load);
        store.data=Arrays.copyOf(valid,12);
        assertThrows(IOException.class,vault::load);
    }

    @Test public void v1EnvelopeUpgradesConservativelyWithoutDiscardingState() throws Exception {
        byte[] header={'A','S','T','R','A','V',1};
        Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE,keys.get(true));cipher.updateAAD(header);
        byte[] encrypted=cipher.doFinal(ORIGINAL),nonce=cipher.getIV();
        store.data=new byte[header.length+nonce.length+encrypted.length];
        System.arraycopy(header,0,store.data,0,header.length);
        System.arraycopy(nonce,0,store.data,header.length,nonce.length);
        System.arraycopy(encrypted,0,store.data,header.length+nonce.length,encrypted.length);
        assertArrayEquals(ORIGINAL,vault.load());
        assertThrows(IOException.class,()->vault.replace(ORIGINAL,NEXT));
        assertThrows(IOException.class,()->vault.open(NEXT,true,null));
        assertEquals(0,store.writes);
        assertTrue(vault.open(ORIGINAL,true,null).pending());
        assertEquals(2,store.data[6]);
        assertFalse(process(2).open(null,true,NEXT).pending());
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void freshNonceAndAuthenticatedRoundTrip() throws Exception {
        vault.replace(null,ORIGINAL);
        byte[] first=store.data.clone();
        vault.replace(ORIGINAL,ORIGINAL);
        assertFalse(Arrays.equals(Arrays.copyOfRange(first,7,19),Arrays.copyOfRange(store.data,7,19)));
        assertArrayEquals(ORIGINAL,vault.load());
    }

    @Test public void staleAndFailedWritesKeepCommittedState() throws Exception {
        vault.replace(null,ORIGINAL);
        assertThrows(IOException.class,()->vault.replace(NEXT,NEXT));
        store.failWrite=true;
        assertThrows(IOException.class,()->vault.replace(ORIGINAL,NEXT));
        assertArrayEquals(ORIGINAL,vault.load());
        store.failWrite=false;
        vault.replace(ORIGINAL,NEXT);
        assertArrayEquals(NEXT,vault.load());
    }

    @Test public void unavailableReadAndOversizeDoNotBecomeEmptyState() throws Exception {
        store.failRead=true;
        assertThrows(IOException.class,vault::load);
        assertThrows(IOException.class,()->vault.replace(null,NEXT));
        store.failRead=false;
        assertThrows(IOException.class,()->vault.replace(null,new byte[EncryptedStateVault.MAX_STATE_BYTES+1]));
        assertThrows(IOException.class,()->vault.open(new byte[0],false,null));
        assertEquals(0,store.writes);
    }
}
