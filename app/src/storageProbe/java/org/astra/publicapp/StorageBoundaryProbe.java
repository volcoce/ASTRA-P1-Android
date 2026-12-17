package org.astra.publicapp;

import android.content.Context;
import android.net.Uri;
import android.webkit.WebResourceResponse;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Compiled only in the opt-in isolated debug variant; armed in-process by instrumentation. */
final class StorageBoundaryProbe {
    private static volatile String armed, reached;
    private static final CountDownLatch NEVER = new CountDownLatch(1);
    private StorageBoundaryProbe() {}

    static void arm(Context context, String phase) {
        if (!BuildConfig.ENCRYPTED_STORAGE_TEST
                || !"org.astra.publicapp.preview.storagetest".equals(context.getPackageName())
                || armed != null || !phase.matches("boundary-(first-write|native-commit|readback|marker|cleanup)")) {
            throw new AssertionError("invalid isolated boundary probe");
        }
        armed = phase;
    }

    static boolean reached(String phase) { return phase.equals(reached); }

    static void beforeWrite(File base, FileOutputStream output, byte[] envelope) throws IOException {
        if (!"boundary-first-write".equals(armed)) return;
        if (base.exists() || envelope.length <= 32) throw new IOException("not the first vault write");
        // Interrupt the actual AtomicFile output, not a separately recreated file.
        output.write(envelope, 0, 32);
        output.getFD().sync();
        park(armed);
    }

    static void afterWrite(File base) throws IOException {
        if (!"boundary-native-commit".equals(armed)) return;
        if (!base.isFile()) throw new IOException("vault commit missing");
        // Real finishWrite returned, before the vault's authenticated read-back.
        park(armed);
    }

    private static void park(String phase) throws IOException {
        reached = phase;
        try { NEVER.await(120, TimeUnit.SECONDS); }
        catch (InterruptedException error) { Thread.currentThread().interrupt(); throw new IOException(error); }
        throw new IOException("host did not stop at native boundary");
    }

    static WebResourceResponse intercept(Uri uri, WebResourceResponse response) {
        String phase = armed;
        if (response == null || phase == null || !"https".equals(uri.getScheme())
                || !"appassets.androidplatform.net".equals(uri.getHost())
                || !"/assets/local-state.js".equals(uri.getPath())) return response;
        String anchor;
        switch (phase) {
            case "boundary-readback":
                anchor = "      const state=oldState??checkedSnapshot(stored.raw);";
                break;
            case "boundary-marker":
                anchor = "      if(localStorage.getItem(migrationMarker)!=='1')throw Error('Ownership marker unavailable');";
                break;
            case "boundary-cleanup":
                anchor = "      revision=stored.revision;";
                break;
            default: return response;
        }
        // Pause inside the actual served migration function. Only this in-memory
        // response is instrumented; checked-in and ordinary APK assets stay exact.
        try (InputStream input = response.getData(); ByteArrayOutputStream output = new ByteArrayOutputStream()) {
            byte[] buffer = new byte[8192];
            int count;
            while ((count = input.read(buffer)) != -1) output.write(buffer, 0, count);
            String source = output.toString(StandardCharsets.UTF_8.name());
            int at = source.indexOf(anchor);
            if (at < 0 || source.indexOf(anchor, at + anchor.length()) >= 0)
                throw new IOException("boundary anchor missing or ambiguous");
            String pause = "      window.__astraStorageProbe='" + phase + "';await new Promise(()=>{});\n";
            String injected = source.substring(0, at) + pause + source.substring(at);
            // The marker test must stop AFTER setting AND reading back ownership.
            if ("boundary-marker".equals(phase)) {
                injected = source.substring(0, at + anchor.length()) + "\n" + pause
                        + source.substring(at + anchor.length());
            }
            return new WebResourceResponse(response.getMimeType(), response.getEncoding(),
                    new ByteArrayInputStream(injected.getBytes(StandardCharsets.UTF_8)));
        } catch (IOException error) {
            throw new IllegalStateException("isolated migration probe unavailable", error);
        }
    }
}
