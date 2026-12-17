package org.astra.publicapp;

import static org.junit.Assert.*;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import org.junit.Test;

public final class NativeStorageProtocolTest {
    private static final String PREFIX = "v1|0123456789abcdef0123456789abcdef|";
    private static final String HOST = "appassets.androidplatform.net";
    private static final String PAGE = "https://" + HOST + "/assets/index.html";
    private static final String RAW = "{\"note\":\"étoile|fixture\"}";
    private byte[] state;
    private int writes;
    private boolean unavailable;
    private final NativeStorageProtocol protocol = new NativeStorageProtocol(
            new NativeStorageProtocol.Storage() {
                public byte[] load() throws IOException {
                    if (unavailable) throw new IOException("private detail");
                    return state;
                }
                public void replace(byte[] previous, byte[] next) throws IOException {
                    if (!Arrays.equals(previous, state)) throw new IOException("changed");
                    state = next.clone();
                    writes++;
                }
            }, raw -> { if (!raw.startsWith("{") || !raw.endsWith("}")) throw new IOException(); });

    @Test public void restrictsOriginFrameAndExactPage() {
        assertTrue(NativeStorageProtocol.accepts(true,"https",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(false,"https",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"http",HOST,-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https","other.invalid",-1,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,444,null,PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,443,"user",PAGE,HOST,PAGE));
        assertFalse(NativeStorageProtocol.accepts(true,"https",HOST,443,null,PAGE+"?x",HOST,PAGE));
    }

    @Test public void exactSnapshotAndRevisionRoundTrip() {
        assertEquals(PREFIX+"loaded|-|",protocol.execute(PREFIX+"load"));
        String saved = protocol.execute(PREFIX+"replace|-|"+RAW);
        assertTrue(saved.matches(PREFIX.replace("|","\\|")+"saved\\|[0-9a-f]{64}\\|"));
        String revision = saved.split("\\|")[3];
        assertEquals(PREFIX+"loaded|"+revision+"|"+RAW,protocol.execute(PREFIX+"load"));
        assertArrayEquals(RAW.getBytes(StandardCharsets.UTF_8),state);
        assertTrue(protocol.execute(PREFIX+"replace|"+revision+"|{}").contains("|saved|"));
        assertEquals(2,writes);
    }

    @Test public void staleRevisionNeverOverwrites() {
        protocol.execute(PREFIX+"replace|-|"+RAW);
        assertEquals(PREFIX+"error|conflict|",protocol.execute(PREFIX+"replace|-|{}"));
        assertEquals(1,writes);
    }

    @Test public void invalidOperationsAndFramingNeverWrite() {
        assertNull(protocol.execute("v2|0123456789abcdef0123456789abcdef|load"));
        assertNull(protocol.execute("v1|bad|load"));
        for (String request : new String[]{"load|extra","delete","replace|bad|{}","replace|-","key","file|path"}) {
            assertEquals(PREFIX+"error|invalid|",protocol.execute(PREFIX+request));
        }
        assertEquals(0,writes);
    }

    @Test public void storageFailureIsNotAnEmptySnapshot() {
        unavailable=true;
        assertEquals(PREFIX+"error|storage-failed|",protocol.execute(PREFIX+"load"));
        assertEquals(PREFIX+"error|storage-failed|",protocol.execute(PREFIX+"replace|-|{}"));
        assertEquals(0,writes);
    }

    @Test public void malformedAndOversizedSnapshotRejected() {
        assertEquals(PREFIX+"error|storage-failed|",protocol.execute(PREFIX+"replace|-|not JSON"));
        assertEquals(PREFIX+"error|size|",protocol.execute(PREFIX+"replace|-|"));
        String oversized = "x".repeat(NativeStorageProtocol.MAX_MESSAGE_CHARS);
        assertEquals(PREFIX+"error|size|",protocol.execute(PREFIX+"replace|-|"+oversized));
        assertEquals(0,writes);
    }
}
