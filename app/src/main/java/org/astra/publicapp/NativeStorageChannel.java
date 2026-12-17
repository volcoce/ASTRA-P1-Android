package org.astra.publicapp;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.webkit.WebView;
import androidx.webkit.JavaScriptReplyProxy;
import androidx.webkit.WebMessageCompat;
import androidx.webkit.WebViewCompat;
import androidx.webkit.WebViewFeature;
import java.io.IOException;
import java.security.GeneralSecurityException;
import java.util.Collections;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;
import org.json.JSONTokener;
import org.json.JSONException;

/** UI-thread entry and frame-bound replies; one outstanding request on a worker. */
final class NativeStorageChannel {
    private final Context context;
    private final WebView view;
    private final String page;
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private volatile long generation;
    private volatile boolean closed;
    private boolean ready, busy;

    private NativeStorageChannel(Context context, WebView view, String origin, String host, String page) {
        this.context = context.getApplicationContext();
        this.view = view;
        this.page = page;
        WebViewCompat.addWebMessageListener(view, "ASTRA_NATIVE_STORAGE", Collections.singleton(origin),
                (sender, message, source, mainFrame, reply) -> {
                    if (closed || !ready || sender != view || message.getType() != WebMessageCompat.TYPE_STRING
                            || !NativeStorageProtocol.accepts(mainFrame, source.getScheme(), source.getHost(),
                            source.getPort(), source.getUserInfo(), view.getUrl(), host, page)) return;
                    receive(message.getData(), reply);
                });
    }

    static NativeStorageChannel install(Context context, WebView view, String origin, String host, String page) {
        if (!WebViewFeature.isFeatureSupported(WebViewFeature.WEB_MESSAGE_LISTENER)) return null;
        return new NativeStorageChannel(context, view, origin, host, page);
    }

    void pageStarted() { generation++; ready = false; }
    void pageFinished(String url) {
        ready = !closed && page.equals(url) && page.equals(view.getUrl());
        if (ready) view.evaluateJavascript("window.ASTRA_STORAGE_READY=true;window.dispatchEvent(new Event('astra-storage-ready'));", null);
    }
    void close() {
        closed = true;
        generation++;
        ready = false;
        worker.shutdown(); // An already-running atomic commit may finish; no reply after destruction.
    }

    private void receive(String data, JavaScriptReplyProxy reply) {
        if (data == null) return;
        if (data.length() > NativeStorageProtocol.MAX_MESSAGE_CHARS || busy) {
            send(reply, NativeStorageProtocol.errorFor(data, busy ? "busy" : "size"));
            return;
        }
        busy = true;
        long requestGeneration = generation;
        worker.execute(() -> {
            String result = null;
            if (!closed && requestGeneration == generation) {
                try {
                    AndroidEncryptedStorage vault = new AndroidEncryptedStorage(context);
                    NativeStorageProtocol.Storage storage = new NativeStorageProtocol.Storage() {
                        public byte[] load() throws IOException, GeneralSecurityException { return vault.load(); }
                        public void replace(byte[] expected, byte[] next) throws IOException, GeneralSecurityException {
                            vault.replace(expected, next);
                        }
                    };
                    result = new NativeStorageProtocol(storage, NativeStorageChannel::validateObject).execute(data);
                } catch (IOException | RuntimeException error) {
                    result = NativeStorageProtocol.errorFor(data, "storage-failed");
                }
            }
            final String response = result;
            ui.post(() -> {
                busy = false;
                if (!closed && ready && generation == requestGeneration && page.equals(view.getUrl())) {
                    send(reply, response);
                }
            });
        });
    }

    private static void validateObject(String snapshot) throws IOException {
        // Shape check only; the shared v1 state owner validates the complete semantic contract.
        try {
            JSONTokener parser = new JSONTokener(snapshot);
            if (!(parser.nextValue() instanceof JSONObject) || parser.nextClean() != 0) {
                throw new IOException("Invalid snapshot object");
            }
        } catch (JSONException error) {
            throw new IOException("Invalid snapshot object");
        }
    }

    private static void send(JavaScriptReplyProxy reply, String result) {
        if (result == null) return;
        try { reply.postMessage(result); }
        catch (RuntimeException ignored) { /* Frame gone; never replay a write or log state. */ }
    }
}
