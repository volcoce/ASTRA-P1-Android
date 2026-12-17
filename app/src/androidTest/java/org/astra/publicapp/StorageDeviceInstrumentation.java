package org.astra.publicapp;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.graphics.Bitmap;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.view.View;
import android.view.ViewGroup;
import java.io.ByteArrayInputStream;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import org.json.JSONObject;
import org.json.JSONTokener;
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
    private static final byte[] ORIGINAL = "{\"profile\":null,\"appearance\":\"dark\",\"journal\":{\"2000-01-02\":{\"mood\":3,\"energy\":4,\"tags\":[],\"note\":\"SYNTHETIC-DEVICE-FIXTURE\",\"updatedAt\":\"\"}},\"journalDrafts\":{\"2000-01-03\":{\"mood\":2,\"energy\":null,\"tags\":[],\"note\":\"Draft\",\"updatedAt\":\"\"}},\"calendarEvents\":[{\"id\":\"fixture\",\"title\":\"Event\",\"start\":\"2000-01-04\",\"end\":\"2000-01-04\",\"allDay\":true,\"startTime\":\"\",\"endTime\":\"\",\"color\":\"blue\",\"note\":\"\"}]}".getBytes(StandardCharsets.UTF_8);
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
            seedLegacy(context);
            Activity first = launch(context);
            WebView web = findWebView(first);
            awaitTrue(web, "window.ASTRA_ENCRYPTED_REQUIRED===true && localStorage.getItem('astra-native-storage-v1')==='1' && localStorage.getItem('astra-public-v1')===null && document.querySelector('#app').childElementCount>0");
            check(Arrays.equals(ORIGINAL,storage.load()), "actual WebView migration exact bytes");
            check("\"dark\"".equals(evaluate(web,"document.documentElement.dataset.astraTheme")), "appearance restored");
            // Mutate via the actual UI, not a second bridge client.
            check("true".equals(evaluate(web,"(()=>{const b=document.getElementById('settingsButton');if(!b)return false;b.click();return true})()")), "open settings");
            check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-settings-section=appearance]');if(!b)return false;b.click();return true})()")), "appearance settings");
            check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-appearance=light]');if(!b)return false;b.click();return true})()")), "save appearance");
            byte[] updated = awaitAppearance(storage,"light");
            JSONObject before = new JSONObject(new String(ORIGINAL,StandardCharsets.UTF_8));
            JSONObject after = new JSONObject(new String(updated,StandardCharsets.UTF_8));
            for(String field:new String[]{"journal","journalDrafts","calendarEvents"}) {
                check(before.get(field).toString().equals(after.get(field).toString()), "record preservation: "+field);
            }
            finishActivity(first);
            Activity restarted = launch(context);
            WebView reopenedView = findWebView(restarted);
            awaitTrue(reopenedView,"localStorage.getItem('astra-public-v1')===null && document.querySelector('#app').childElementCount>0 && document.documentElement.dataset.astraTheme==='light'");
            check(Arrays.equals(updated,storage.load()),"restart read-back");
            finishActivity(restarted);
            AndroidEncryptedStorage reopened = new AndroidEncryptedStorage(context);
            check(Arrays.equals(updated,reopened.load()), "authenticated reopen");
            byte[] encrypted = java.nio.file.Files.readAllBytes(vaultFile.toPath());
            check(!new String(encrypted, StandardCharsets.ISO_8859_1).contains("SYNTHETIC-DEVICE-FIXTURE"), "plaintext sentinel");
            keys.load(null);
            check(keys.getKey(ALIAS,null).getEncoded()==null, "non-exportable key");
            try { reopened.replace(NEXT,NEXT); throw new AssertionError("stale write accepted"); }
            catch(IOException expected) { /* CAS rejected. */ }
            check(Arrays.equals(updated,reopened.load()), "stale write preservation");
            reopened.replace(updated,NEXT);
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
            Activity damagedStartup = launch(context);
            WebView damagedView = findWebView(damagedStartup);
            awaitTrue(damagedView,"!!document.querySelector('dialog[aria-label=\"Récupération du stockage\"][open]') && localStorage.getItem('astra-public-v1')===null");
            finishActivity(damagedStartup);
            keys.deleteEntry(ALIAS); // Destructive only in the explicitly isolated fresh package.
            try { reopened.replace(null,NEXT); throw new AssertionError("missing key reset"); }
            catch(GeneralSecurityException expected) { /* Fail closed. */ }
            check(!keys.containsAlias(ALIAS), "lost key not recreated");
            check(Arrays.equals(damaged,java.nio.file.Files.readAllBytes(vaultFile.toPath())), "ciphertext preserved");
            result.putString("stream","\nASTRA_STORAGE_DEVICE_PASS\n");
            finish(Activity.RESULT_OK,result);
        } catch(Throwable error) {
            result.putString("stream","\nASTRA_STORAGE_DEVICE_FAIL: "+error.getClass().getSimpleName()
                    +(error instanceof AssertionError ? ": "+error.getMessage() : "")+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }

    private void seedLegacy(Context context) throws Exception {
        final String url="https://appassets.androidplatform.net/assets/seed.html";
        AtomicReference<WebView> seed=new AtomicReference<>();
        AtomicReference<String> result=new AtomicReference<>();
        CountDownLatch latch=new CountDownLatch(1);
        runOnMainSync(()->{
            WebView view=new WebView(context);
            seed.set(view);
            view.getSettings().setJavaScriptEnabled(true);
            view.getSettings().setDomStorageEnabled(true);
            view.setWebViewClient(new WebViewClient(){
                @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest request){
                    return new WebResourceResponse("text/html","UTF-8",new ByteArrayInputStream(
                            "<!doctype html><title>Synthetic fixture</title>".getBytes(StandardCharsets.UTF_8)));
                }
                @Override public void onPageFinished(WebView v,String finished){
                    if(!url.equals(finished))return;
                    v.evaluateJavascript("localStorage.setItem('astra-public-v1',"+
                            JSONObject.quote(new String(ORIGINAL,StandardCharsets.UTF_8))+
                            ");localStorage.getItem('astra-public-v1')",value->{result.set(value);latch.countDown();});
                }
            });
            view.loadUrl(url);
        });
        try{
            check(latch.await(30,TimeUnit.SECONDS),"legacy fixture seed timeout");
            check(new String(ORIGINAL,StandardCharsets.UTF_8).equals(new JSONTokener(result.get()).nextValue()),"legacy fixture seed");
        }finally{runOnMainSync(()->{if(seed.get()!=null)seed.get().destroy();});}
    }

    private Activity launch(Context context) {
        Intent intent=new Intent(Intent.ACTION_MAIN).setClassName(context,MainActivity.class.getName())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Activity activity=startActivitySync(intent);
        waitForIdleSync();
        return activity;
    }
    private void finishActivity(Activity activity) {
        runOnMainSync(activity::finish);
        waitForIdleSync();
    }
    private WebView findWebView(Activity activity) {
        AtomicReference<WebView> ref=new AtomicReference<>();
        runOnMainSync(()->ref.set(find(activity.findViewById(android.R.id.content))));
        check(ref.get()!=null,"WebView missing or unsupported provider");
        return ref.get();
    }
    private static WebView find(View view) {
        if(view instanceof WebView)return (WebView)view;
        if(view instanceof ViewGroup){
            ViewGroup group=(ViewGroup)view;
            for(int i=0;i<group.getChildCount();i++){
                WebView child=find(group.getChildAt(i));
                if(child!=null)return child;
            }
        }
        return null;
    }
    private String evaluate(WebView view,String script) throws Exception {
        CountDownLatch latch=new CountDownLatch(1);
        AtomicReference<String> result=new AtomicReference<>();
        runOnMainSync(()->view.evaluateJavascript(script,value->{result.set(value);latch.countDown();}));
        check(latch.await(10,TimeUnit.SECONDS),"JavaScript evaluation timeout");
        return result.get();
    }
    private void awaitTrue(WebView view,String script) throws Exception {
        long end=android.os.SystemClock.elapsedRealtime()+45000;
        while(android.os.SystemClock.elapsedRealtime()<end){
            if("true".equals(evaluate(view,script)))return;
            Thread.sleep(250);
        }
        throw new AssertionError("WebView state timeout");
    }
    private static byte[] awaitAppearance(AndroidEncryptedStorage storage,String appearance) throws Exception {
        long end=android.os.SystemClock.elapsedRealtime()+30000;
        while(android.os.SystemClock.elapsedRealtime()<end){
            byte[] state=storage.load();
            if(state!=null&&appearance.equals(new JSONObject(new String(state,StandardCharsets.UTF_8)).optString("appearance")))return state;
            Thread.sleep(250);
        }
        throw new AssertionError("UI write acknowledgement timeout");
    }

    private static void check(boolean condition,String name) {
        if(!condition)throw new AssertionError(name);
    }
}
