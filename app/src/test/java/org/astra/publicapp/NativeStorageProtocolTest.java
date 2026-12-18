package org.astra.publicapp;

import static org.junit.Assert.*;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import javax.crypto.spec.SecretKeySpec;
import org.junit.Test;

public final class NativeStorageProtocolTest {
    private static final String PREFIX="v2|0123456789abcdef0123456789abcdef|";
    private static final String HOST="appassets.androidplatform.net";
    private static final String PAGE="https://"+HOST+"/assets/index.html";
    private static final String RAW="{\"note\":\"étoile|fixture\"}";
    private static final String REV="a".repeat(64);
    private byte[] envelope;
    private int writes;
    private boolean unavailable;
    private final EncryptedStateVault.BlobStore blobs=new EncryptedStateVault.BlobStore(){
        public byte[] read() throws IOException {
            if(unavailable)throw new IOException("private detail");
            return envelope==null?null:envelope.clone();
        }
        public void write(byte[] bytes){envelope=bytes.clone();writes++;}
    };
    private NativeStorageProtocol protocol(int epoch) {
        byte[] token=new byte[16];token[0]=(byte)epoch;
        EncryptedStateVault vault=new EncryptedStateVault(allow->new SecretKeySpec(new byte[32],"AES"),blobs,token);
        return new NativeStorageProtocol(new NativeStorageProtocol.Storage(){
            public EncryptedStateVault.Record open(byte[] legacy,boolean owned,byte[] initial)
                    throws IOException,GeneralSecurityException {return vault.open(legacy,owned,initial);}
            public EncryptedStateVault.Record loadRecord() throws IOException,GeneralSecurityException {return vault.loadRecord();}
            public EncryptedStateVault.Record replaceRecord(EncryptedStateVault.Record expected,byte[] next)
                    throws IOException,GeneralSecurityException {return vault.replaceRecord(expected,next);}
        },raw->{if(!raw.startsWith("{")||!raw.endsWith("}"))throw new IOException();});
    }

    @Test public void restrictsOriginFrameAndExactPage(){
        assertTrue(NativeStorageProtocol.accepts(true,"https",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(false,"https",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"http",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https","other.invalid",-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,444,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,443,"user",PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,443,null,PAGE+"?x",HOST,PAGE));
    }

    @Test public void exactSnapshotAndRevisionRoundTrip(){
        NativeStorageProtocol p=protocol(1);
        String opened=p.execute(PREFIX+"open|N0|"+RAW);
        assertTrue(opened.contains("|opened|")&&opened.endsWith("|ready|"+RAW));
        assertFalse(p.pendingOpen());
        String revision=opened.split("\\|")[3];
        assertTrue(p.execute(PREFIX+"replace|"+revision+"|{}").contains("|saved|"));
        assertEquals(2,writes);
        assertTrue(protocol(2).execute(PREFIX+"open|N0|"+RAW).endsWith("|ready|{}"));
        assertEquals(2,writes);
    }

    @Test public void writesRequirePageOpenAndIndependentCleanupConfirmation(){
        NativeStorageProtocol first=protocol(1);
        assertEquals(PREFIX+"error|not-ready|",first.execute(PREFIX+"replace|"+REV+"|{}"));
        String pending=first.execute(PREFIX+"open|L0|"+RAW);
        assertTrue(pending.endsWith("|pending|"+RAW));
        assertTrue(first.pendingOpen());
        String revision=pending.split("\\|")[3];
        assertEquals(PREFIX+"error|not-ready|",first.execute(PREFIX+"replace|"+revision+"|{}"));
        assertEquals(PREFIX+"error|invalid|",first.execute(PREFIX+"open|N1|{}"));
        assertTrue(protocol(1).execute(PREFIX+"open|N1|{}").endsWith("|pending|"+RAW));
        NativeStorageProtocol second=protocol(2);
        String ready=second.execute(PREFIX+"open|N0|{}");
        assertTrue(ready.endsWith("|ready|"+RAW));
        assertFalse(second.pendingOpen());
        assertTrue(second.execute(PREFIX+"replace|"+ready.split("\\|")[3]+"|{}").contains("|saved|"));
    }

    @Test public void staleRevisionNeverOverwrites(){
        NativeStorageProtocol p=protocol(1);p.execute(PREFIX+"open|N0|"+RAW);
        assertEquals(PREFIX+"error|conflict|",p.execute(PREFIX+"replace|"+REV+"|{}"));
        assertEquals(1,writes);
    }

    @Test public void invalidOperationsAndFramingNeverWrite(){
        assertNull(protocol(1).execute("v1|0123456789abcdef0123456789abcdef|load"));
        assertNull(protocol(1).execute("v2|bad|open|N0|{}"));
        for(String request:new String[]{"load","delete","open|bad|{}","open|N0","replace|bad|{}","key","file|path"})
            assertEquals(PREFIX+"error|invalid|",protocol(1).execute(PREFIX+request));
        assertEquals(0,writes);
    }

    @Test public void storageFailureIsNotAnEmptySnapshot(){
        unavailable=true;
        NativeStorageProtocol p=protocol(1);
        assertEquals(PREFIX+"error|storage-failed|",p.execute(PREFIX+"open|N0|{}"));
        assertFalse(p.pendingOpen());
        assertEquals(PREFIX+"error|not-ready|",p.execute(PREFIX+"replace|"+REV+"|{}"));
        assertEquals(0,writes);
    }

    @Test public void malformedAndOversizedSnapshotRejected(){
        assertEquals(PREFIX+"error|storage-failed|",protocol(1).execute(PREFIX+"open|N0|not JSON"));
        assertEquals(PREFIX+"error|size|",protocol(1).execute(PREFIX+"open|N0|"));
        String oversized="x".repeat(NativeStorageProtocol.MAX_MESSAGE_CHARS);
        assertEquals(PREFIX+"error|size|",protocol(1).execute(PREFIX+"open|N0|"+oversized));
        assertEquals(0,writes);
    }
}
