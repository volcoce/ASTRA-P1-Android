package org.astra.publicapp;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.util.regex.Pattern;

/** Versioned, bounded snapshot transport. No paths, key operations or legacy deletion. */
final class NativeStorageProtocol {
    static final int MAX_MESSAGE_CHARS = EncryptedStateVault.MAX_STATE_BYTES + 128;
    private static final Pattern ID = Pattern.compile("[0-9a-f]{32}");
    private static final Pattern REVISION = Pattern.compile("-|[0-9a-f]{64}");
    interface Storage {
        byte[] load() throws IOException, GeneralSecurityException;
        void replace(byte[] expected, byte[] next) throws IOException, GeneralSecurityException;
    }
    interface SnapshotValidator {
        void validate(String snapshot) throws IOException;
    }
    private final Storage storage;
    private final SnapshotValidator validator;

    NativeStorageProtocol(Storage storage, SnapshotValidator validator) {
        this.storage = storage;
        this.validator = validator;
    }

    static boolean accepts(boolean mainFrame, String scheme, String host, int port,
                           String userInfo, String currentUrl, String expectedHost, String expectedPage) {
        return mainFrame && "https".equals(scheme) && expectedHost.equals(host)
                && (port == -1 || port == 443) && userInfo == null
                && expectedPage.equals(currentUrl);
    }

    private static String requestId(String message) {
        if (message == null || message.length() < 36 || !message.startsWith("v1|")
                || message.charAt(35) != '|') return null;
        String id = message.substring(3, 35);
        return ID.matcher(id).matches() ? id : null;
    }

    static String errorFor(String message, String code) {
        String id = requestId(message);
        return id == null ? null : "v1|" + id + "|error|" + code + "|";
    }

    String execute(String message) {
        String id = requestId(message);
        if (id == null) return null;
        if (message.length() > MAX_MESSAGE_CHARS) return errorFor(message, "size");
        String[] parts = message.split("\\|", 5);
        try {
            if (parts.length == 3 && "load".equals(parts[2])) {
                byte[] state = storage.load();
                String payload = state == null ? "" : StandardCharsets.UTF_8.newDecoder()
                        .decode(ByteBuffer.wrap(state)).toString();
                if (state != null) validator.validate(payload);
                return "v1|" + id + "|loaded|" + revision(state) + "|" + payload;
            }
            if (parts.length != 5 || !"replace".equals(parts[2])
                    || !REVISION.matcher(parts[3]).matches()) return errorFor(message, "invalid");
            // Reject invalid encoding and size, never substitute characters or truncate.
            ByteBuffer encoded = StandardCharsets.UTF_8.newEncoder().encode(CharBuffer.wrap(parts[4]));
            if (encoded.remaining() == 0 || encoded.remaining() > EncryptedStateVault.MAX_STATE_BYTES) {
                return errorFor(message, "size");
            }
            validator.validate(parts[4]);
            byte[] next = new byte[encoded.remaining()];
            encoded.get(next);
            byte[] previous = storage.load();
            if (!revision(previous).equals(parts[3])) return errorFor(message, "conflict");
            storage.replace(previous, next); // Vault performs a second compare and authenticated read-back.
            return "v1|" + id + "|saved|" + revision(next) + "|";
        } catch (IOException | GeneralSecurityException | RuntimeException error) {
            // Never disclose snapshot content, filenames, keys or exception messages.
            return errorFor(message, "storage-failed");
        }
    }

    private static String revision(byte[] bytes) throws GeneralSecurityException {
        if (bytes == null) return "-";
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(bytes);
        char[] result = new char[digest.length * 2];
        String hex = "0123456789abcdef";
        for (int i = 0; i < digest.length; i++) {
            result[i * 2] = hex.charAt((digest[i] & 255) >>> 4);
            result[i * 2 + 1] = hex.charAt(digest[i] & 15);
        }
        return new String(result);
    }
}
