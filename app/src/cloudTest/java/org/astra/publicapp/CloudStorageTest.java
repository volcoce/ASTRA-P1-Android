package org.astra.publicapp;

import static org.junit.Assert.*;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.view.View;
import android.view.ViewGroup;
import android.webkit.WebView;
import androidx.test.platform.app.InstrumentationRegistry;
import java.io.File;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.GeneralSecurityException;
import java.security.KeyStore;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.Test;

/**
 * One fresh-fixture JUnit test for remote physical devices.
 * Deliberately narrower than the emulator's crash/backup/force-stop suite.
 * Never install against real Preview, release, or an existing user vault.
 */
public final class CloudStorageTest {
    private static final String TEST_PACKAGE = "org.astra.publicapp.preview.storagetest";
    private static final String ALIAS = "astra.local-state.v1";
    private static final byte[] FIRST = ("{\"profile\":null,\"appearance\":\"dark\","
            + "\"journal\":{\"2000-01-02\":{\"mood\":3,\"energy\":4,\"tags\":[],"
            + "\"note\":\"SYNTHETIC-CLOUD-FIXTURE\",\"updatedAt\":\"\"}},"
            + "\"journalDrafts\":{},\"calendarEvents\":[]}").getBytes(StandardCharsets.UTF_8);
    private static final byte[] NEXT = ("{\"profile\":null,\"appearance\":\"light\","
            + "\"journal\":{\"2000-01-02\":{\"mood\":3,\"energy\":4,\"tags\":[],"
            + "\"note\":\"SYNTHETIC-CLOUD-FIXTURE\",\"updatedAt\":\"\"}},"
            + "\"journalDrafts\":{},\"calendarEvents\":[]}").getBytes(StandardCharsets.UTF_8);

    @Test public void isolatedKeystoreWebViewAndTamperFailClosed() throws Exception {
        Instrumentation instrumentation = InstrumentationRegistry.getInstrumentation();
        Context context = instrumentation.getTargetContext();
        assertEquals("Never operate on Preview or release", TEST_PACKAGE, context.getPackageName());
        assertTrue("Cloud build must opt into isolated storage", BuildConfig.ENCRYPTED_STORAGE_TEST);
        assertFalse("Credential-protected storage required", context.isDeviceProtectedStorage());

        File vaultFile = new File(context.getNoBackupFilesDir(), "astra-state.vault");
        KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        assertFalse("Test must start with a fresh sandbox", vaultFile.exists());
        assertFalse("Test must never reuse a pre-existing key", keys.containsAlias(ALIAS));

        AndroidEncryptedStorage storage = new AndroidEncryptedStorage(context);
        assertNull(storage.load());
        EncryptedStateVault.Record initial = storage.open(null, false, FIRST);
        assertFalse("Fresh native record must be writable", initial.pending());
        assertFalse("Fresh record must not claim legacy migration", initial.hasMigration());
        assertArrayEquals(FIRST, storage.load());
        assertTrue(vaultFile.isFile());
        assertTrue(keys.containsAlias(ALIAS));
        assertNull("Non-exportable Keystore key required", keys.getKey(ALIAS, null).getEncoded());
        byte[] ciphertext = Files.readAllBytes(vaultFile.toPath());
        assertFalse("Synthetic plaintext found in ciphertext",
                new String(ciphertext, StandardCharsets.ISO_8859_1)
                        .contains("SYNTHETIC-CLOUD-FIXTURE"));

        // Exercise the real test-package Activity and the trusted WebView page.
        // This verifies startup on a physical provider without real user data.
        Activity activity = null;
        try {
            Intent intent = new Intent(Intent.ACTION_MAIN)
                    .setClassName(context, MainActivity.class.getName())
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
            activity = instrumentation.startActivitySync(intent);
            instrumentation.waitForIdleSync();
            AtomicReference<WebView> view = new AtomicReference<>();
            Activity launched = activity;
            instrumentation.runOnMainSync(() ->
                    view.set(find(launched.findViewById(android.R.id.content))));
            assertNotNull("Actual app WebView was not created", view.get());
            boolean published = false;
            for (int attempt = 0; attempt < 30 && !published; attempt++) {
                published = "true".equals(evaluate(instrumentation, view.get(),
                        "window.ASTRA_ENCRYPTED_REQUIRED===true"
                        + " && localStorage.getItem('astra-public-v1')===null"
                        + " && document.querySelector('#app')?.childElementCount>0"
                        + " && document.documentElement.dataset.astraTheme==='dark'"));
                if (!published) Thread.sleep(1000);
            }
            assertTrue("Native state did not reach actual WebView UI", published);
        } finally {
            if (activity != null) {
                Activity launched = activity;
                instrumentation.runOnMainSync(launched::finish);
                instrumentation.waitForIdleSync();
            }
        }
        assertArrayEquals("UI startup must not rewrite the synthetic bytes", FIRST, storage.load());

        EncryptedStateVault.Record updated = storage.replaceRecord(storage.loadRecord(), NEXT);
        assertArrayEquals(NEXT, updated.bytes());
        assertArrayEquals(NEXT, new AndroidEncryptedStorage(context).load());
        try {
            storage.replaceRecord(initial, NEXT);
            fail("Stale compare-and-swap accepted");
        } catch (java.io.IOException expected) { /* Exact stale write must fail. */ }
        assertArrayEquals(NEXT, storage.load());

        // Corrupt only the newly created synthetic vault; tampering must not
        // reset, rewrite or silently regenerate any data/key.
        try (RandomAccessFile file = new RandomAccessFile(vaultFile, "rw")) {
            long last = file.length() - 1;
            file.seek(last);
            int value = file.read();
            file.seek(last);
            file.write(value ^ 1);
            file.getFD().sync();
        }
        byte[] damaged = Files.readAllBytes(vaultFile.toPath());
        try {
            storage.load();
            fail("Tampered authenticated record accepted");
        } catch (GeneralSecurityException expected) { /* AES-GCM tag rejection. */ }
        assertArrayEquals(damaged, Files.readAllBytes(vaultFile.toPath()));

        keys.deleteEntry(ALIAS); // Synthetic sandbox ONLY; no personal package.
        try {
            storage.load();
            fail("Unreadable ciphertext accepted after simulated key loss");
        } catch (GeneralSecurityException expected) { /* Fail closed. */ }
        assertFalse("Lost key silently regenerated", keys.containsAlias(ALIAS));
        assertArrayEquals(damaged, Files.readAllBytes(vaultFile.toPath()));
    }

    private static WebView find(View v) {
        if (v instanceof WebView) return (WebView)v;
        if (v instanceof ViewGroup) {
            ViewGroup group = (ViewGroup)v;
            for (int i = 0; i < group.getChildCount(); i++) {
                WebView child = find(group.getChildAt(i));
                if (child != null) return child;
            }
        }
        return null;
    }

    private static String evaluate(Instrumentation instrumentation, WebView web, String script)
            throws InterruptedException {
        CountDownLatch done = new CountDownLatch(1);
        AtomicReference<String> result = new AtomicReference<>();
        instrumentation.runOnMainSync(() ->
                web.evaluateJavascript(script, value -> { result.set(value); done.countDown(); }));
        assertTrue("WebView JavaScript probe timed out", done.await(10, TimeUnit.SECONDS));
        return result.get();
    }
}
