package org.astra.publicapp;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.regex.Pattern;

/** Versioned, bounded snapshot transport. No paths, key operations or legacy deletion. */
final class NativeStorageProtocol {
    static final int MAX_MESSAGE_CHARS = EncryptedStateVault.MAX_STATE_BYTES + 128;
    private static final Pattern ID = Pattern.compile("[0-9a-f]{32}");
    private static final Pattern REVISION = Pattern.compile("[0-9a-f]{64}");
    interface Storage {
        EncryptedStateVault.Record open(byte[] legacy, boolean ownedMarker, byte[] initial)
                throws IOException, GeneralSecurityException;
        EncryptedStateVault.Record loadRecord() throws IOException, GeneralSecurityException;
        EncryptedStateVault.Record replaceRecord(EncryptedStateVault.Record expected, byte[] next)
                throws IOException, GeneralSecurityException;
    }
    interface SnapshotValidator {
        void validate(String snapshot) throws IOException;
    }
    private final Storage storage;
    private final SnapshotValidator validator;
    private boolean opened, writable, pendingOpen;

    NativeStorageProtocol(Storage storage, SnapshotValidator validator) {
        this.storage = storage;
        this.validator = validator;
    }

    boolean pendingOpen() { return pendingOpen; }

    static boolean accepts(boolean mainFrame, String scheme, String host, int port,
                           String userInfo, String currentUrl, String expectedHost, String expectedPage) {
        return mainFrame && "https".equals(scheme) && expectedHost.equals(host)
                && (port == -1 || port == 443) && userInfo == null
                && expectedPage.equals(currentUrl);
    }

    private static String requestId(String message) {
        if (message == null || message.length() < 36 || !message.startsWith("v2|")
                || message.charAt(35) != '|') return null;
        String id = message.substring(3, 35);
        return ID.matcher(id).matches() ? id : null;
    }

    static String errorFor(String message, String code) {
        String id = requestId(message);
        return id == null ? null : "v2|" + id + "|error|" + code + "|";
    }

    String execute(String message) {
        String id = requestId(message);
        if (id == null) return null;
        if (message.length() > MAX_MESSAGE_CHARS) return errorFor(message, "size");
        String[] parts = message.split("\\|", 5);
        try {
            if (parts.length != 5) return errorFor(message, "invalid");
            boolean opening = "open".equals(parts[2]);
            boolean replacing = "replace".equals(parts[2]);
            if (opening) {
                if (opened || !parts[3].matches("[LN][01]")) return errorFor(message, "invalid");
                opened = true; // One startup negotiation per trusted page generation.
            } else if (!replacing || !REVISION.matcher(parts[3]).matches()) {
                return errorFor(message, "invalid");
            } else if (!writable) {
                return errorFor(message, "not-ready");
            }
            ByteBuffer encoded = StandardCharsets.UTF_8.newEncoder().encode(CharBuffer.wrap(parts[4]));
            if (encoded.remaining() == 0 || encoded.remaining() > EncryptedStateVault.MAX_STATE_BYTES)
                return errorFor(message, "size");
            validator.validate(parts[4]);
            byte[] next = new byte[encoded.remaining()];
            encoded.get(next);
            if (opening) {
                boolean legacy = parts[3].charAt(0) == 'L';
                boolean owned = parts[3].charAt(1) == '1';
                EncryptedStateVault.Record record = storage.open(legacy ? next : null, owned, legacy ? null : next);
                String raw = StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(record.bytes())).toString();
                validator.validate(raw);
                pendingOpen = record.pending();
                writable = !pendingOpen;
                return "v2|" + id + "|opened|" + record.revision() + "|"
                        + (writable ? "ready" : "pending") + "|" + raw;
            }
            EncryptedStateVault.Record previous = storage.loadRecord();
            if (previous == null || !previous.revision().equals(parts[3]))
                return errorFor(message, "conflict");
            if (previous.pending()) {
                writable = false;
                return errorFor(message, "not-ready");
            }
            EncryptedStateVault.Record saved = storage.replaceRecord(previous, next);
            return "v2|" + id + "|saved|" + saved.revision() + "|";
        } catch (IOException | GeneralSecurityException | RuntimeException error) {
            writable = false;
            pendingOpen = false;
            return errorFor(message, "storage-failed");
        }
    }
}
