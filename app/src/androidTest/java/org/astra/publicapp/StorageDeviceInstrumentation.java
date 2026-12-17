package org.astra.publicapp;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.os.Bundle;
import java.io.File;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;

/** Platform-only checks. Refuse to touch the normal preview or release identity. */
public final class StorageDeviceInstrumentation extends Instrumentation {
    private static final String TEST_PACKAGE = "org.astra.publicapp.preview.storagetest";
    private static final String ALIAS = "astra.local-state.v1";
    private static final byte[] ORIGINAL = "{\"profile\":null,\"journal\":{\"2000-01-02\":{\"note\":\"SYNTHETIC-DEVICE-FIXTURE\"}},\"journalDrafts\":{},\"calendarEvents\":[]}".getBytes(StandardCharsets.UTF_8);
    private static final byte[] NEXT = "{\"profile\":null,\"journal\":{},\"journalDrafts\":{},\"calendarEvents\":[]}".getBytes(StandardCharsets.UTF_8);

    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Context context = getTargetContext();
            check(TEST_PACKAGE.equals(context.getPackageName()), "isolated package required");
            File vaultFile = new File(context.getNoBackupFilesDir(), "astra-state.vault");
            check(!vaultFile.exists() && !new File(vaultFile.getPath()+".new").exists()
                    && !new File(vaultFile.getPath()+".bak").exists(), "fresh test install required");
            KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
            keys.load(null);
            check(!keys.containsAlias(ALIAS), "fresh test key required");

            AndroidEncryptedStorage storage = new AndroidEncryptedStorage(context);
            check(storage.load()==null, "initial absence");
            final byte[][] legacy = {ORIGINAL.clone()};
            EncryptedStateVault.LegacyState source = new EncryptedStateVault.LegacyState() {
                public byte[] readValidated() { return legacy[0]; }
                public boolean removeIfUnchanged(byte[] expected) {
                    if(!Arrays.equals(legacy[0], expected)) return false;
                    legacy[0]=null;
                    return true;
                }
            };
            check(storage.migrate(source)==EncryptedStateVault.MigrationResult.MIGRATED, "migration");
            check(legacy[0]==null, "legacy cleanup");
            AndroidEncryptedStorage reopened = new AndroidEncryptedStorage(context);
            check(Arrays.equals(ORIGINAL,reopened.load()), "authenticated reopen");
            byte[] encrypted = java.nio.file.Files.readAllBytes(vaultFile.toPath());
            check(!new String(encrypted, StandardCharsets.ISO_8859_1).contains("SYNTHETIC-DEVICE-FIXTURE"), "plaintext sentinel");
            keys.load(null);
            check(keys.getKey(ALIAS,null).getEncoded()==null, "non-exportable key");
            try { reopened.replace(NEXT,NEXT); throw new AssertionError("stale write accepted"); }
            catch(IOException expected) { /* CAS rejected. */ }
            check(Arrays.equals(ORIGINAL,reopened.load()), "stale write preservation");
            reopened.replace(ORIGINAL,NEXT);
            check(Arrays.equals(NEXT,new AndroidEncryptedStorage(context).load()), "persisted replacement");

            try(RandomAccessFile file=new RandomAccessFile(vaultFile,"rw")) {
                long last=file.length()-1;
                file.seek(last);int value=file.read();file.seek(last);file.write(value^1);
                file.getFD().sync();
            }
            byte[] damaged=java.nio.file.Files.readAllBytes(vaultFile.toPath());
            try { reopened.load(); throw new AssertionError("tampering accepted"); }
            catch(GeneralSecurityException expected) { /* GCM tag rejected. */ }
            check(Arrays.equals(damaged,java.nio.file.Files.readAllBytes(vaultFile.toPath())), "tamper preserved");
            keys.deleteEntry(ALIAS); // Destructive only in the explicitly isolated fresh package.
            try { reopened.replace(null,NEXT); throw new AssertionError("missing key reset"); }
            catch(GeneralSecurityException expected) { /* Fail closed. */ }
            check(!keys.containsAlias(ALIAS), "lost key not recreated");
            check(Arrays.equals(damaged,java.nio.file.Files.readAllBytes(vaultFile.toPath())), "ciphertext preserved");
            result.putString("stream","\nASTRA_STORAGE_DEVICE_PASS\n");
            finish(Activity.RESULT_OK,result);
        } catch(Throwable error) {
            result.putString("stream","\nASTRA_STORAGE_DEVICE_FAIL: "+error.getClass().getSimpleName()+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }

    private static void check(boolean condition,String name) {
        if(!condition)throw new AssertionError(name);
    }
}
