package org.astra.publicapp;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Opaque state bytes; the existing shared state contract owns JSON and validation. */
final class EncryptedStateVault {
    static final int MAX_STATE_BYTES = 16 * 1024 * 1024;
    private static final byte[] HEADER = {'A', 'S', 'T', 'R', 'A', 'V', 1};
    private static final int NONCE_BYTES = 12;
    private static final int TAG_BYTES = 16;
    static final int MAX_ENVELOPE_BYTES = MAX_STATE_BYTES + HEADER.length + NONCE_BYTES + TAG_BYTES;

    interface KeySource {
        // Never create a key when an existing envelope must be decrypted.
        SecretKey get(boolean allowCreate) throws GeneralSecurityException, IOException;
    }

    interface BlobStore {
        // Null means confirmed absence; any unreadable or uncertain state must throw.
        byte[] read() throws IOException;
        // Atomic replacement: failure must not discard the prior committed file.
        void write(byte[] envelope) throws IOException;
    }

    interface LegacyState {
        // Exact validated v1 bytes, not a sanitized/re-serialized substitute.
        byte[] readValidated() throws IOException;
        // Caller must serialize all legacy writers and compare/remove as one operation.
        boolean removeIfUnchanged(byte[] expected) throws IOException;
    }

    enum MigrationResult { NO_LEGACY, MIGRATED, LEGACY_CHANGED }

    private final KeySource keys;
    private final BlobStore blobs;

    EncryptedStateVault(KeySource keys, BlobStore blobs) {
        this.keys = keys;
        this.blobs = blobs;
    }

    synchronized byte[] load() throws GeneralSecurityException, IOException {
        byte[] envelope = blobs.read();
        return envelope == null ? null : decrypt(envelope);
    }

    // Compare the entire last committed state before accepting a new snapshot.
    synchronized void replace(byte[] expected, byte[] next)
            throws GeneralSecurityException, IOException {
        validate(next);
        byte[] previous = load();
        if (!Arrays.equals(previous, expected)) {
            throw new IOException("State changed; recovery or reload required");
        }
        commit(next, previous == null);
    }

    synchronized MigrationResult migrate(LegacyState legacy)
            throws GeneralSecurityException, IOException {
        byte[] snapshot = legacy.readValidated();
        byte[] current = load(); // Fail closed on corruption or missing key.
        if (snapshot == null) return MigrationResult.NO_LEGACY;
        validate(snapshot);
        if (current == null) {
            commit(snapshot, true);
        } else if (!Arrays.equals(current, snapshot)) {
            // A prior interrupted migration or a competing writer; never pick a winner.
            throw new IOException("Legacy and encrypted state differ; recovery required");
        }
        // Re-read and authenticate before allowing any legacy removal, including retries.
        if (!Arrays.equals(snapshot, load())) throw new IOException("Migration read-back failed");
        return legacy.removeIfUnchanged(snapshot.clone())
                ? MigrationResult.MIGRATED : MigrationResult.LEGACY_CHANGED;
    }

    private static void validate(byte[] state) throws IOException {
        if (state == null || state.length == 0 || state.length > MAX_STATE_BYTES) {
            throw new IOException("State size outside supported bounds");
        }
    }

    private void commit(byte[] state, boolean allowCreate)
            throws GeneralSecurityException, IOException {
        SecretKey key = keys.get(allowCreate);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key); // Provider generates fresh random nonce.
        byte[] nonce = cipher.getIV();
        if (nonce == null || nonce.length != NONCE_BYTES) {
            throw new GeneralSecurityException("Unexpected GCM nonce size");
        }
        cipher.updateAAD(HEADER);
        byte[] encrypted = cipher.doFinal(state);
        if (encrypted.length != state.length + TAG_BYTES) {
            throw new GeneralSecurityException("Unexpected GCM tag size");
        }
        byte[] envelope = new byte[HEADER.length + NONCE_BYTES + encrypted.length];
        System.arraycopy(HEADER, 0, envelope, 0, HEADER.length);
        System.arraycopy(nonce, 0, envelope, HEADER.length, NONCE_BYTES);
        System.arraycopy(encrypted, 0, envelope, HEADER.length + NONCE_BYTES, encrypted.length);
        blobs.write(envelope);
        // Verify even if the platform atomic-file API reports no write error.
        if (!Arrays.equals(state, load())) throw new IOException("State read-back failed");
    }

    private byte[] decrypt(byte[] envelope) throws GeneralSecurityException, IOException {
        int offset = HEADER.length + NONCE_BYTES;
        if (envelope.length <= offset + TAG_BYTES || envelope.length > MAX_ENVELOPE_BYTES
                || !Arrays.equals(HEADER, Arrays.copyOf(envelope, HEADER.length))) {
            throw new IOException("Unsupported or damaged vault envelope");
        }
        SecretKey key = keys.get(false);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key,
                new GCMParameterSpec(TAG_BYTES * 8, envelope, HEADER.length, NONCE_BYTES));
        cipher.updateAAD(HEADER);
        byte[] state = cipher.doFinal(envelope, offset, envelope.length - offset);
        validate(state);
        return state;
    }
}
