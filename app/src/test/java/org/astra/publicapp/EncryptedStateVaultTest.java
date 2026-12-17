package org.astra.publicapp;

import static org.junit.Assert.*;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;
import org.junit.Test;

/** Real JVM AES-GCM; fake atomic persistence/legacy/key availability for fault injection. */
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
            if (unavailable || (key == null && !allowCreate)) {
                throw new GeneralSecurityException("key unavailable");
            }
            if (key == null) {
                key = new SecretKeySpec(new byte[32], "AES"); // Test only.
                creations++;
            }
            return key;
        }
    }

    private static final class Legacy implements EncryptedStateVault.LegacyState {
        byte[] data = ORIGINAL.clone();
        boolean failCleanup, changeOnCleanup, invalid;
        int removals;
        public byte[] readValidated() throws IOException {
            if (invalid) throw new IOException("invalid legacy");
            return data == null ? null : data.clone();
        }
        public boolean removeIfUnchanged(byte[] expected) throws IOException {
            if (failCleanup) throw new IOException("cleanup interrupted");
            if (changeOnCleanup) data = NEXT.clone();
            if (!Arrays.equals(data, expected)) return false;
            data = null;
            removals++;
            return true;
        }
    }

    private final Store store = new Store();
    private final Keys keys = new Keys();
    private final Legacy legacy = new Legacy();
    private final EncryptedStateVault vault = new EncryptedStateVault(keys, store);

    @Test public void exactV1MigrationAndRestart() throws Exception {
        assertEquals(EncryptedStateVault.MigrationResult.MIGRATED, vault.migrate(legacy));
        assertNull(legacy.data);
        assertEquals(1, legacy.removals);
        assertArrayEquals(ORIGINAL, new EncryptedStateVault(keys, store).load());
        assertFalse(new String(store.data, StandardCharsets.ISO_8859_1).contains("Synthetic journal"));
        assertEquals(1, keys.creations);
        assertEquals(EncryptedStateVault.MigrationResult.NO_LEGACY, vault.migrate(legacy));
    }

    @Test public void interruptedWritePreservesLegacy() throws Exception {
        store.failWrite = true;
        assertThrows(IOException.class, () -> vault.migrate(legacy));
        assertArrayEquals(ORIGINAL, legacy.data);
        assertNull(store.data);
        store.failWrite = false;
        assertEquals(EncryptedStateVault.MigrationResult.MIGRATED, vault.migrate(legacy));
        assertArrayEquals(ORIGINAL, vault.load());
    }

    @Test public void droppedWriteCannotAuthorizeCleanup() throws Exception {
        store.dropWrite = true;
        assertThrows(IOException.class, () -> vault.migrate(legacy));
        assertArrayEquals(ORIGINAL, legacy.data);
        assertEquals(0, legacy.removals);
    }

    @Test public void interruptedCleanupResumesWithoutRewriting() throws Exception {
        legacy.failCleanup = true;
        assertThrows(IOException.class, () -> vault.migrate(legacy));
        assertArrayEquals(ORIGINAL, vault.load());
        assertArrayEquals(ORIGINAL, legacy.data);
        legacy.failCleanup = false;
        assertEquals(EncryptedStateVault.MigrationResult.MIGRATED,
                new EncryptedStateVault(keys, store).migrate(legacy));
        assertEquals(1, store.writes);
        assertNull(legacy.data);
    }

    @Test public void changedLegacyAndConflictNeverDiscardEitherCopy() throws Exception {
        legacy.changeOnCleanup = true;
        assertEquals(EncryptedStateVault.MigrationResult.LEGACY_CHANGED, vault.migrate(legacy));
        assertArrayEquals(NEXT, legacy.data);
        assertArrayEquals(ORIGINAL, vault.load());
        assertThrows(IOException.class, () -> vault.migrate(legacy));
        assertArrayEquals(NEXT, legacy.data);
        assertArrayEquals(ORIGINAL, vault.load());
    }

    @Test public void malformedLegacyIsNeverRemoved() throws Exception {
        legacy.invalid = true;
        assertThrows(IOException.class, () -> vault.migrate(legacy));
        assertNull(store.data);
        assertArrayEquals(ORIGINAL, legacy.data);
    }

    @Test public void missingKeyDoesNotGenerateReplacement() throws Exception {
        vault.replace(null, ORIGINAL);
        keys.key = null;
        assertThrows(GeneralSecurityException.class, vault::load);
        assertThrows(GeneralSecurityException.class, () -> vault.replace(ORIGINAL, NEXT));
        assertThrows(GeneralSecurityException.class, () -> vault.migrate(legacy));
        assertEquals(1, keys.creations);
        assertArrayEquals(ORIGINAL, legacy.data);
        assertEquals(1, store.writes);
    }

    @Test public void tamperedCiphertextFailsClosed() throws Exception {
        vault.replace(null, ORIGINAL);
        store.data[store.data.length - 1] ^= 1;
        byte[] damaged = store.data.clone();
        assertThrows(GeneralSecurityException.class, vault::load);
        assertThrows(GeneralSecurityException.class, () -> vault.migrate(legacy));
        assertArrayEquals(damaged, store.data);
        assertArrayEquals(ORIGINAL, legacy.data);
    }

    @Test public void unknownVersionAndTruncationFailClosed() throws Exception {
        vault.replace(null, ORIGINAL);
        byte[] valid = store.data.clone();
        store.data[6] = 2;
        assertThrows(IOException.class, vault::load);
        store.data = Arrays.copyOf(valid, 12);
        assertThrows(IOException.class, vault::load);
    }

    @Test public void freshNonceAndAuthenticatedRoundTrip() throws Exception {
        vault.replace(null, ORIGINAL);
        byte[] first = store.data.clone();
        vault.replace(ORIGINAL, ORIGINAL);
        assertFalse(Arrays.equals(Arrays.copyOfRange(first, 7, 19),
                Arrays.copyOfRange(store.data, 7, 19)));
        assertArrayEquals(ORIGINAL, vault.load());
    }

    @Test public void staleAndFailedWritesKeepCommittedState() throws Exception {
        vault.replace(null, ORIGINAL);
        assertThrows(IOException.class, () -> vault.replace(NEXT, NEXT));
        store.failWrite = true;
        assertThrows(IOException.class, () -> vault.replace(ORIGINAL, NEXT));
        assertArrayEquals(ORIGINAL, vault.load());
        store.failWrite = false;
        vault.replace(ORIGINAL, NEXT);
        assertArrayEquals(NEXT, vault.load());
    }

    @Test public void unavailableReadAndOversizeDoNotBecomeEmptyState() throws Exception {
        store.failRead = true;
        assertThrows(IOException.class, vault::load);
        assertThrows(IOException.class, () -> vault.replace(null, NEXT));
        store.failRead = false;
        assertThrows(IOException.class, () -> vault.replace(null,
                new byte[EncryptedStateVault.MAX_STATE_BYTES + 1]));
        assertEquals(0, store.writes);
    }
}
