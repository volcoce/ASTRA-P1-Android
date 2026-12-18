package org.astra.publicapp;

import android.content.Context;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.AtomicFile;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.security.Key;
import java.security.KeyStore;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;

/**
 * Android platform adapter. Not wired to the live WebView until migration and
 * physical-device acceptance are complete. Call off the main thread.
 */
final class AndroidEncryptedStorage {
    private static final String PROVIDER = "AndroidKeyStore";
    private static final String ALIAS = "astra.local-state.v1";
    private static final String FILE_NAME = "astra-state.vault";
    private static final Object PROCESS_LOCK = new Object();
    private final EncryptedStateVault vault;

    AndroidEncryptedStorage(Context context) throws IOException {
        if (context.isDeviceProtectedStorage()) {
            throw new IOException("Credential-protected storage required");
        }
        File directory = context.getNoBackupFilesDir();
        if (!directory.isDirectory()) throw new IOException("Vault directory unavailable");
        vault = new EncryptedStateVault(AndroidEncryptedStorage::key,
                new AtomicBlob(new File(directory, FILE_NAME)));
    }

    byte[] load() throws GeneralSecurityException, IOException {
        synchronized (PROCESS_LOCK) {
            return loadChecked();
        }
    }

    void replace(byte[] expected, byte[] next) throws GeneralSecurityException, IOException {
        synchronized (PROCESS_LOCK) {
            loadChecked(); // Missing ciphertext with a surviving key is not a fresh install.
            vault.replace(expected, next);
        }
    }

    EncryptedStateVault.Record open(byte[] legacy, boolean ownedMarker, byte[] initial)
            throws GeneralSecurityException, IOException {
        synchronized (PROCESS_LOCK) {
            loadCheckedRecord();
            return vault.open(legacy, ownedMarker, initial);
        }
    }

    EncryptedStateVault.Record loadRecord() throws GeneralSecurityException, IOException {
        synchronized (PROCESS_LOCK) { return loadCheckedRecord(); }
    }

    EncryptedStateVault.Record replaceRecord(EncryptedStateVault.Record expected, byte[] next)
            throws GeneralSecurityException, IOException {
        synchronized (PROCESS_LOCK) {
            loadCheckedRecord();
            return vault.replaceRecord(expected, next);
        }
    }

    private byte[] loadChecked() throws GeneralSecurityException, IOException {
        EncryptedStateVault.Record record = loadCheckedRecord();
        return record == null ? null : record.bytes();
    }

    private EncryptedStateVault.Record loadCheckedRecord() throws GeneralSecurityException, IOException {
        EncryptedStateVault.Record record = vault.loadRecord();
        if (record == null) {
            KeyStore store = KeyStore.getInstance(PROVIDER);
            store.load(null);
            if (store.containsAlias(ALIAS)) {
                throw new IOException("Vault file missing while key exists; recovery required");
            }
        }
        return record;
    }

    private static SecretKey key(boolean allowCreate) throws GeneralSecurityException, IOException {
        KeyStore store = KeyStore.getInstance(PROVIDER);
        store.load(null);
        Key existing = store.getKey(ALIAS, null);
        if (existing instanceof SecretKey) return (SecretKey) existing;
        if (existing != null || store.containsAlias(ALIAS) || !allowCreate) {
            throw new GeneralSecurityException("Vault key unavailable; recovery required");
        }
        KeyGenerator generator = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, PROVIDER);
        generator.init(new KeyGenParameterSpec.Builder(ALIAS,
                KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setRandomizedEncryptionRequired(true)
                .build());
        return generator.generateKey();
    }

    private static final class AtomicBlob implements EncryptedStateVault.BlobStore {
        private final File base;
        private final AtomicFile file;

        AtomicBlob(File base) {
            this.base = base;
            file = new AtomicFile(base);
        }

        @Override public byte[] read() throws IOException {
            try (FileInputStream input = file.openRead()) {
                ByteArrayOutputStream bytes = new ByteArrayOutputStream();
                byte[] buffer = new byte[8192];
                int count;
                while ((count = input.read(buffer)) != -1) {
                    if (bytes.size() > EncryptedStateVault.MAX_ENVELOPE_BYTES - count) {
                        throw new IOException("Vault envelope too large");
                    }
                    bytes.write(buffer, 0, count);
                }
                return bytes.toByteArray();
            } catch (FileNotFoundException error) {
                // Incomplete first write, inaccessible directory or old backup is
                // not an empty vault. Never silently discard recovery material.
                File parent = base.getParentFile();
                if (parent == null || !parent.isDirectory() || !parent.canRead()
                        || !parent.canWrite() || base.exists()
                        || new File(base.getPath() + ".bak").exists()
                        || new File(base.getPath() + ".new").exists()) {
                    throw error;
                }
                return null;
            }
        }

        @Override public void write(byte[] envelope) throws IOException {
            FileOutputStream output = file.startWrite();
            try {
                StorageBoundaryProbe.beforeWrite(base, output, envelope);
                output.write(envelope);
                output.getFD().sync();
                file.finishWrite(output);
            } catch (IOException | RuntimeException error) {
                file.failWrite(output);
                throw error;
            }
            StorageBoundaryProbe.afterWrite(base);
        }
    }
}
