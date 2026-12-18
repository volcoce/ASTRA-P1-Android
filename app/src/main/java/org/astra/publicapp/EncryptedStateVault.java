package org.astra.publicapp;

import java.io.IOException;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.Arrays;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** State and migration provenance share one authenticated atomic envelope. */
final class EncryptedStateVault {
    static final int MAX_STATE_BYTES = 16 * 1024 * 1024;
    private static final byte[] HEADER = {'A', 'S', 'T', 'R', 'A', 'V', 2};
    private static final int NONCE_BYTES = 12, TAG_BYTES = 16, DIGEST_BYTES = 32, EPOCH_BYTES = 16;
    private static final int METADATA_BYTES = 1 + DIGEST_BYTES + EPOCH_BYTES;
    static final int MAX_ENVELOPE_BYTES = MAX_STATE_BYTES + METADATA_BYTES + HEADER.length + NONCE_BYTES + TAG_BYTES;
    private static final byte[] PROCESS_EPOCH = new byte[EPOCH_BYTES];
    static { new SecureRandom().nextBytes(PROCESS_EPOCH); }

    interface KeySource {
        SecretKey get(boolean allowCreate) throws GeneralSecurityException, IOException;
    }
    interface BlobStore {
        byte[] read() throws IOException;
        void write(byte[] envelope) throws IOException;
    }

    /** Legacy envelope version 1 has no authenticated migration provenance. */
    static final class Record {
        private static final int V1 = -1, NATIVE = 0, PENDING = 1, READY = 2;
        private final int mode;
        private final byte[] state, digest, epoch;

        private Record(int mode, byte[] state, byte[] digest, byte[] epoch) {
            this.mode = mode;
            this.state = state.clone();
            this.digest = digest == null ? null : digest.clone();
            this.epoch = epoch == null ? null : epoch.clone();
        }
        byte[] bytes() { return state.clone(); }
        boolean pending() { return mode == PENDING || mode == V1; }
        boolean hasMigration() { return digest != null; }
        String revision() throws GeneralSecurityException {
            return hex(hash(mode == V1 ? state : encode()));
        }
        private byte[] encode() {
            byte[] out = new byte[METADATA_BYTES + state.length];
            out[0] = (byte) mode;
            if (digest != null) System.arraycopy(digest, 0, out, 1, DIGEST_BYTES);
            if (epoch != null) System.arraycopy(epoch, 0, out, 1 + DIGEST_BYTES, EPOCH_BYTES);
            System.arraycopy(state, 0, out, METADATA_BYTES, state.length);
            return out;
        }
    }

    private final KeySource keys;
    private final BlobStore blobs;
    private final byte[] processEpoch;

    EncryptedStateVault(KeySource keys, BlobStore blobs) { this(keys, blobs, PROCESS_EPOCH); }

    /** Inject process epochs only for deterministic JVM tests. */
    EncryptedStateVault(KeySource keys, BlobStore blobs, byte[] processEpoch) {
        if (processEpoch.length != EPOCH_BYTES) throw new IllegalArgumentException("Invalid process epoch");
        this.keys = keys;
        this.blobs = blobs;
        this.processEpoch = processEpoch.clone();
    }

    synchronized Record loadRecord() throws GeneralSecurityException, IOException {
        byte[] envelope = blobs.read();
        return envelope == null ? null : decrypt(envelope);
    }

    synchronized byte[] load() throws GeneralSecurityException, IOException {
        Record record = loadRecord();
        return record == null ? null : record.bytes();
    }

    /**
     * The trusted origin reports the exact observed legacy bytes, or absence.
     * The vault, not the WebView marker, owns migration state. A cleanup cannot
     * authorize new writes until another app process observes legacy absence.
     */
    synchronized Record open(byte[] legacy, boolean ownedMarker, byte[] initial)
            throws GeneralSecurityException, IOException {
        if (legacy != null) validate(legacy);
        Record current = loadRecord();
        if (current == null) {
            if (ownedMarker) throw new IOException("Previously owned vault missing");
            if (legacy == null) {
                validate(initial);
                return commit(new Record(Record.NATIVE, initial, null, null), true);
            }
            return commit(new Record(Record.PENDING, legacy, hash(legacy), processEpoch), true);
        }
        if (current.mode == Record.V1) {
            // Previous inactive/test envelope has no provenance. Never infer
            // that a different legacy snapshot is safe to remove.
            if (legacy != null && !Arrays.equals(current.state, legacy))
                throw new IOException("Conflicting legacy state");
            return commit(new Record(Record.PENDING, current.state, hash(current.state), processEpoch), false);
        }
        if (legacy != null) {
            // After later saves an older exact migration copy may reappear.
            // Only the authenticated original digest authorizes its removal.
            if (current.digest == null || !MessageDigest.isEqual(current.digest, hash(legacy)))
                throw new IOException("Conflicting legacy state");
            if (current.mode == Record.PENDING && Arrays.equals(current.epoch, processEpoch))
                return current;
            return commit(new Record(Record.PENDING, current.state, current.digest, processEpoch), false);
        }
        if (current.mode == Record.PENDING && !Arrays.equals(current.epoch, processEpoch)) {
            return commit(new Record(Record.READY, current.state, current.digest, null), false);
        }
        return current;
    }

    /** Native-only fixture/API. Live transport must open and compare a Record first. */
    synchronized void replace(byte[] expected, byte[] next)
            throws GeneralSecurityException, IOException {
        validate(next);
        Record previous = loadRecord();
        if (!Arrays.equals(previous == null ? null : previous.state, expected))
            throw new IOException("State changed; recovery or reload required");
        if (previous == null) { commit(new Record(Record.NATIVE, next, null, null), true); return; }
        replaceRecord(previous, next);
    }

    synchronized Record replaceRecord(Record expected, byte[] next)
            throws GeneralSecurityException, IOException {
        validate(next);
        Record previous = loadRecord();
        if (previous == null || expected == null || !same(previous, expected))
            throw new IOException("State changed; recovery or reload required");
        if (previous.pending()) throw new IOException("Migration cleanup not confirmed");
        return commit(new Record(previous.mode, next, previous.digest, null), false);
    }

    private static boolean same(Record a, Record b) {
        return a != null && b != null && a.mode == b.mode && Arrays.equals(a.state, b.state)
                && Arrays.equals(a.digest, b.digest) && Arrays.equals(a.epoch, b.epoch);
    }

    private static void validate(byte[] state) throws IOException {
        if (state == null || state.length == 0 || state.length > MAX_STATE_BYTES)
            throw new IOException("State size outside supported bounds");
    }

    private Record commit(Record record, boolean allowCreate)
            throws GeneralSecurityException, IOException {
        validate(record.state);
        SecretKey key = keys.get(allowCreate);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key);
        byte[] nonce = cipher.getIV();
        if (nonce == null || nonce.length != NONCE_BYTES)
            throw new GeneralSecurityException("Unexpected GCM nonce size");
        cipher.updateAAD(HEADER);
        byte[] payload = record.encode();
        byte[] encrypted = cipher.doFinal(payload);
        if (encrypted.length != payload.length + TAG_BYTES)
            throw new GeneralSecurityException("Unexpected GCM tag size");
        byte[] envelope = new byte[HEADER.length + NONCE_BYTES + encrypted.length];
        System.arraycopy(HEADER, 0, envelope, 0, HEADER.length);
        System.arraycopy(nonce, 0, envelope, HEADER.length, NONCE_BYTES);
        System.arraycopy(encrypted, 0, envelope, HEADER.length + NONCE_BYTES, encrypted.length);
        blobs.write(envelope);
        Record readBack = loadRecord();
        if (!same(record, readBack)) throw new IOException("State/metadata read-back failed");
        return readBack;
    }

    private Record decrypt(byte[] envelope) throws GeneralSecurityException, IOException {
        int offset = HEADER.length + NONCE_BYTES;
        if (envelope.length <= offset + TAG_BYTES || envelope.length > MAX_ENVELOPE_BYTES
                || !Arrays.equals(Arrays.copyOf(HEADER, 6), Arrays.copyOf(envelope, 6))
                || (envelope[6] != 1 && envelope[6] != 2))
            throw new IOException("Unsupported or damaged vault envelope");
        SecretKey key = keys.get(false);
        Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE, key,
                new GCMParameterSpec(TAG_BYTES * 8, envelope, HEADER.length, NONCE_BYTES));
        cipher.updateAAD(Arrays.copyOf(envelope, HEADER.length));
        byte[] payload = cipher.doFinal(envelope, offset, envelope.length - offset);
        if (envelope[6] == 1) {
            validate(payload);
            return new Record(Record.V1, payload, null, null);
        }
        if (payload.length <= METADATA_BYTES) throw new IOException("Invalid vault metadata");
        int mode = payload[0];
        byte[] digest = Arrays.copyOfRange(payload, 1, 1 + DIGEST_BYTES);
        byte[] epoch = Arrays.copyOfRange(payload, 1 + DIGEST_BYTES, METADATA_BYTES);
        byte[] state = Arrays.copyOfRange(payload, METADATA_BYTES, payload.length);
        validate(state);
        if (mode == Record.NATIVE) {
            if (!allZero(digest) || !allZero(epoch)) throw new IOException("Invalid native metadata");
            return new Record(mode, state, null, null);
        }
        if (mode == Record.PENDING) return new Record(mode, state, digest, epoch);
        if (mode == Record.READY && allZero(epoch)) return new Record(mode, state, digest, null);
        throw new IOException("Unknown migration metadata");
    }

    private static boolean allZero(byte[] bytes) {
        for (byte value : bytes) if (value != 0) return false;
        return true;
    }

    private static byte[] hash(byte[] bytes) throws GeneralSecurityException {
        return MessageDigest.getInstance("SHA-256").digest(bytes);
    }

    private static String hex(byte[] digest) {
        char[] result = new char[digest.length * 2];
        for (int i = 0; i < digest.length; i++) {
            result[i * 2] = "0123456789abcdef".charAt((digest[i] & 255) >>> 4);
            result[i * 2 + 1] = "0123456789abcdef".charAt(digest[i] & 15);
        }
        return new String(result);
    }
}
