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
import java.io.FileOutputStream;
import android.util.AtomicFile;
import java.security.MessageDigest;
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

    private String phase;
    // Only fixed classifications of synthetic fixture state, never data bytes.
    private String observation = "";
    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        phase = args == null ? null : args.getString("storagePhase");
        start();
    }

    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Context context = getTargetContext();
            check(TEST_PACKAGE.equals(context.getPackageName()), "isolated package required");
            if ("verify-confirmed".equals(phase)) {
                File trace = new File(context.getFilesDir(), "verify-confirmed.trace");
                if (trace.exists() && !trace.delete()) throw new IOException("diagnostic trace reset");
                diagnosticStep(context, "instrumentation-start");
            }
            if (phase != null) {
                runCrashPhase(context, phase);
                result.putString("stream","\n"+observation+"ASTRA_STORAGE_DEVICE_PASS\n");
                finish(Activity.RESULT_OK,result);
                return;
            }
            File vaultFile = new File(context.getNoBackupFilesDir(), "astra-state.vault");
            KeyStore keys = KeyStore.getInstance("AndroidKeyStore");
            keys.load(null);
            AndroidEncryptedStorage storage = new AndroidEncryptedStorage(context);
            check(keys.containsAlias(ALIAS) && vaultFile.isFile(), "prepared test vault required");
            check(storage.loadRecord().hasMigration() && !storage.loadRecord().pending(), "native migration confirmed in independent process");
            check(JSONObject.NULL.equals(legacyValue(context,false)), "confirmed legacy absence");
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
            result.putString("stream","\n"+observation+"ASTRA_STORAGE_DEVICE_FAIL: "+error.getClass().getSimpleName()
                    +(error instanceof AssertionError ? ": "+error.getMessage() : "")+"\n");
            finish(Activity.RESULT_CANCELED,result);
        }
    }


    // Synthetic instrumentation-only breadcrumbs, synced to the sandboxed app's
    // private storage. No state bytes or personal data are logged.
    private void diagnosticStep(Context context, String label) throws IOException {
        File trace = new File(context.getFilesDir(), "verify-confirmed.trace");
        try (FileOutputStream stream = new FileOutputStream(trace, true)) {
            String entry = android.os.SystemClock.elapsedRealtime() + ":" + label + "\n";
            stream.write(entry.getBytes(StandardCharsets.US_ASCII));
            stream.getFD().sync();
        }
    }

    private void seedLegacy(Context context) throws Exception {
        check(new String(ORIGINAL,StandardCharsets.UTF_8).equals(legacyValue(context,true)), "legacy fixture seed");
    }

    private Object legacyValue(Context context, boolean seedFixture) throws Exception {
        return webStorageValue(context,seedFixture,"astra-public-v1");
    }

    private Object webStorageValue(Context context, boolean seedFixture, String key) throws Exception {
        check("astra-public-v1".equals(key)||"astra-native-storage-v1".equals(key),"known storage key");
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
                    String script=(seedFixture?"localStorage.setItem('astra-public-v1',"+
                            JSONObject.quote(new String(ORIGINAL,StandardCharsets.UTF_8))+");":"")+
                            "localStorage.getItem("+JSONObject.quote(key)+")";
                    v.evaluateJavascript(script,value->{result.set(value);latch.countDown();});
                }
            });
            view.loadUrl(url);
        });
        try{
            check(latch.await(30,TimeUnit.SECONDS),"legacy fixture seed timeout");
            return new JSONTokener(result.get()).nextValue();
        }finally{runOnMainSync(()->{if(seed.get()!=null)seed.get().destroy();});}
    }

    // Each phase runs in a newly started target process. The host observes a
    // synced checkpoint and force-stops this exact isolated package while the
    // instrumentation is still parked. No production fault-injection hooks.
    private void runCrashPhase(Context context,String step) throws Exception {
        File base=new File(context.getNoBackupFilesDir(),"astra-state.vault");
        AndroidEncryptedStorage storage=new AndroidEncryptedStorage(context);
        String original=new String(ORIGINAL,StandardCharsets.UTF_8);
        if (step.startsWith("boundary-") || step.startsWith("recover-boundary-")
                || step.equals("key-loss-seed") || step.equals("key-loss") || step.equals("recover-key-loss")
                || step.equals("key-loss-native") || step.equals("recover-key-loss-native")) {
            runActualBoundary(context, step, base, storage, original);
            return;
        }
        switch(step) {
            case "user-restart": {
                check(storage.load()==null && !base.exists(),"fresh UX fixture required");
                seedLegacy(context);
                Activity activity=launch(context);
                WebView web=findWebView(activity);
                check(!awaitMigrationState(web,storage,ORIGINAL),"UX starts pending");
                check("true".equals(evaluate(web,"!!document.getElementById('astraMigrationRestartSettings')")),"system settings action visible");
                checkpoint(context,step);
                break;
            }
            case "backup-seed": {
                check(storage.load()==null && !base.exists(),"fresh backup fixture required");
                seedLegacy(context);
                Activity activity=launch(context);
                check(!awaitMigrationState(findWebView(activity),storage,ORIGINAL),"backup seed pending");
                Thread.sleep(6000);
                // Additional synthetic sentinel in a normally backup-eligible domain.
                try(FileOutputStream output=new FileOutputStream(new File(context.getFilesDir(),"astra-backup-synthetic.txt"))){
                    output.write("ASTRA-BACKUP-SYNTHETIC".getBytes(StandardCharsets.US_ASCII));
                    output.getFD().sync();
                }
                finishActivity(activity);
                return;
            }
            case "backup-empty": {
                KeyStore keys=KeyStore.getInstance("AndroidKeyStore"); keys.load(null);
                check(!keys.containsAlias(ALIAS) && !base.exists()
                        && !new File(base.getPath()+".new").exists() && !new File(base.getPath()+".bak").exists(),
                        "vault and key absent before first startup");
                check(!new File(context.getFilesDir(),"astra-backup-synthetic.txt").exists(),"no restored synthetic file");
                check(JSONObject.NULL.equals(legacyValue(context,false)),"no restored legacy state");
                check(JSONObject.NULL.equals(webStorageValue(context,false,"astra-native-storage-v1")),"no restored marker");
                return;
            }
            case "settle-migration": {
                byte[] expected=storage.load();
                check(expected!=null && storage.loadRecord().hasMigration(),"existing migrated snapshot");
                Activity activity=launch(context);
                boolean ready=awaitMigrationState(findWebView(activity),storage,expected);
                observation=ready?"ASTRA_MIGRATION_READY\n":"ASTRA_MIGRATION_PENDING\n";
                // Give the synthetic WebView an opportunity to flush. Only a
                // subsequent process observing absence can confirm migration.
                Thread.sleep(6000);
                finishActivity(activity);
                return;
            }
            case "verify-confirmed": {
                diagnosticStep(context,"native-record-entry");
                check(storage.loadRecord().hasMigration() && !storage.loadRecord().pending(),"confirmed migration");
                diagnosticStep(context,"native-record-confirmed");
                check(JSONObject.NULL.equals(legacyValue(context,false)),"no legacy resurrection after confirmation");
                diagnosticStep(context,"webview-legacy-absent");
                byte[] expected=storage.load();
                File saved=new File(context.getFilesDir(),"crash-save.sha256");
                if(saved.exists()) check(Arrays.equals(java.nio.file.Files.readAllBytes(saved.toPath()),
                        MessageDigest.getInstance("SHA-256").digest(expected)),"last saved state");
                else check(Arrays.equals(ORIGINAL,expected),"original migrated state");
                byte[] ciphertext=java.nio.file.Files.readAllBytes(base.toPath());
                diagnosticStep(context,"native-snapshot-valid");
                // The real launcher Activity is already in its task after the user restart.
                // Force a separate task for instrumentation so startActivitySync observes
                // a new Activity instead of waiting indefinitely for a reused instance.
                Activity activity=launch(context,true);
                diagnosticStep(context,"activity-launched");
                check(awaitMigrationState(findWebView(activity),storage,expected),"ready after independent restart");
                diagnosticStep(context,"webview-ready");
                check(Arrays.equals(ciphertext,java.nio.file.Files.readAllBytes(base.toPath())),"no rewrite of confirmed vault");
                finishActivity(activity);
                diagnosticStep(context,"instrumentation-finished");
                return;
            }
            case "stale-after-save": {
                check(!storage.loadRecord().pending(),"confirmed before UI save");
                Activity activity=launch(context);
                WebView web=findWebView(activity);
                awaitMigrated(web,"dark");
                check("true".equals(evaluate(web,"(()=>{const b=document.getElementById('settingsButton');if(!b)return false;b.click();return true})()")),"open settings");
                check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-settings-section=appearance]');if(!b)return false;b.click();return true})()")),"appearance settings");
                check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-appearance=light]');if(!b)return false;b.click();return true})()")),"save appearance");
                byte[] saved=awaitAppearance(storage,"light");
                JSONObject before=new JSONObject(original), after=new JSONObject(new String(saved,StandardCharsets.UTF_8));
                for(String field:new String[]{"journal","journalDrafts","calendarEvents"})
                    check(before.get(field).toString().equals(after.get(field).toString()),"saved records: "+field);
                try(FileOutputStream output=new FileOutputStream(new File(context.getFilesDir(),"crash-save.sha256"))){
                    output.write(MessageDigest.getInstance("SHA-256").digest(saved));
                    output.getFD().sync();
                }
                rememberHash(context,base);
                check("true".equals(evaluate(web,"(()=>{localStorage.setItem('astra-public-v1',"+JSONObject.quote(original)+");return localStorage.getItem('astra-public-v1')==="+JSONObject.quote(original)+"})()")),"inject exact synthetic stale legacy");
                Thread.sleep(6000);
                checkpoint(context,step);
                break;
            }
            case "recover-stale-after-save": {
                check(original.equals(legacyValue(context,false)),"stale original survived stop");
                checkHash(context,base);
                byte[] saved=storage.load();
                check(!Arrays.equals(ORIGINAL,saved),"different current snapshot");
                check(Arrays.equals(java.nio.file.Files.readAllBytes(new File(context.getFilesDir(),"crash-save.sha256").toPath()),
                        MessageDigest.getInstance("SHA-256").digest(saved)),"exact latest state");
                Activity activity=launch(context);
                check(!awaitMigrationState(findWebView(activity),storage,saved),"resurrected original re-arms cleanup");
                Thread.sleep(6000);
                finishActivity(activity);
                return;
            }
            case "before-migration":
                check(storage.load()==null,"fresh crash fixture");
                seedLegacy(context);
                check(original.equals(legacyValue(context,false)),"seed read-back");
                checkpoint(context,step);
                break;
            case "after-commit":
                check(original.equals(legacyValue(context,false)),"legacy survived process death");
                check(storage.load()==null,"no premature vault");
                check(storage.open(ORIGINAL,false,null).pending(),"native pending commit");
                check(Arrays.equals(ORIGINAL,storage.load()),"authenticated commit");
                check(original.equals(legacyValue(context,false)),"legacy still present");
                checkpoint(context,step);
                break;
            case "after-cleanup": {
                check(Arrays.equals(ORIGINAL,storage.load()),"committed bytes survived death");
                check(original.equals(legacyValue(context,false)),"both copies survived");
                WebView web=findWebView(launch(context));
                check(!awaitMigrationState(web,storage,ORIGINAL),"cleanup not yet confirmed");
                check(Arrays.equals(ORIGINAL,storage.load()),"resumed migration exact bytes");
                checkpoint(context,step);
                break;
            }
            case "during-write": {
                check(Arrays.equals(ORIGINAL,storage.load()),"cleanup survived death");
                Object legacy=legacyValue(context,false);
                observation="ASTRA_STORAGE_OBSERVATION: baseline post-cleanup legacy="+classifyLegacy(legacy)+"\n";
                check(JSONObject.NULL.equals(legacy),"no legacy resurrection");
                check(!storage.loadRecord().pending(),"native confirmation before writes");
                // Exercise Android AtomicFile itself: a partial replacement is
                // deliberately left open, not finished, when the process dies.
                FileOutputStream partial=new AtomicFile(base).startWrite();
                partial.write(new byte[]{1,2,3,4});
                partial.getFD().sync();
                check(new File(base.getPath()+".new").exists(),"incomplete atomic replacement exists");
                checkpoint(context,step);
                break;
            }
            case "after-save": {
                check(Arrays.equals(ORIGINAL,storage.load()),"previous commit survived partial replacement");
                WebView web=findWebView(launch(context));
                awaitMigrated(web,"dark");
                check("true".equals(evaluate(web,"(()=>{const b=document.getElementById('settingsButton');if(!b)return false;b.click();return true})()")),"open settings");
                check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-settings-section=appearance]');if(!b)return false;b.click();return true})()")),"appearance settings");
                check("true".equals(evaluate(web,"(()=>{const b=document.querySelector('[data-appearance=light]');if(!b)return false;b.click();return true})()")),"save appearance");
                byte[] saved=awaitAppearance(storage,"light");
                awaitTrue(web,"document.documentElement.dataset.astraTheme==='light'");
                // Store only the hash of the synthetic committed snapshot.
                try(FileOutputStream output=new FileOutputStream(new File(context.getFilesDir(),"crash-save.sha256"))){
                    output.write(MessageDigest.getInstance("SHA-256").digest(saved));
                    output.getFD().sync();
                }
                checkpoint(context,step);
                break;
            }
            case "recover": {
                byte[] saved=storage.load();
                check(saved!=null,"committed state after death");
                byte[] expected=java.nio.file.Files.readAllBytes(new File(context.getFilesDir(),"crash-save.sha256").toPath());
                check(Arrays.equals(expected,MessageDigest.getInstance("SHA-256").digest(saved)),"exact last committed bytes");
                JSONObject before=new JSONObject(original);
                JSONObject after=new JSONObject(new String(saved,StandardCharsets.UTF_8));
                for(String field:new String[]{"journal","journalDrafts","calendarEvents"}){
                    check(before.get(field).toString().equals(after.get(field).toString()),"preserved "+field);
                }
                Activity activity=launch(context);
                awaitMigrated(findWebView(activity),"light");
                check(Arrays.equals(saved,storage.load()),"startup did not rewrite saved bytes");
                finishActivity(activity);
                return;
            }
            default: throw new AssertionError("unknown crash phase");
        }
        throw new AssertionError("checkpoint returned without process death");
    }


    // Each new boundary is an independent fresh migration, not a reconstruction
    // of an intermediate state. Only the isolated debug variant has active probes.
    private void runActualBoundary(Context context, String step, File base,
                                   AndroidEncryptedStorage storage, String original) throws Exception {
        KeyStore keys=KeyStore.getInstance("AndroidKeyStore");
        keys.load(null);
        File partial=new File(base.getPath()+".new");
        if (step.equals("key-loss") || step.equals("key-loss-native")) {
            boolean nativeOnly=step.equals("key-loss-native");
            if(nativeOnly) {
                // A separate fresh vault, with no legacy data ever seeded.
                // This isolates actual key loss from migration cleanup durability.
                check(!keys.containsAlias(ALIAS) && storage.load()==null && !base.exists()
                        && !partial.exists(),"fresh native-only key-loss fixture");
                check(JSONObject.NULL.equals(legacyValue(context,false)),"native-only legacy absence");
                check(JSONObject.NULL.equals(webStorageValue(context,false,"astra-native-storage-v1")),"native-only marker absence");
                storage.replace(null,ORIGINAL);
            }
            // In the migration case the independently completed seed run has
            // already exited. The same strict cleanup preconditions still apply.
            check(Arrays.equals(ORIGINAL,storage.load()),"intact authenticated ciphertext before key deletion");
            Object legacy=legacyValue(context,false);
            Object marker=webStorageValue(context,false,"astra-native-storage-v1");
            observation="ASTRA_STORAGE_OBSERVATION: pre-"+step+" legacy="+classifyLegacy(legacy)
                    +" marker="+classifyMarker(marker)+"\n";
            check(JSONObject.NULL.equals(legacy),"durable legacy cleanup before key deletion");
            if(nativeOnly) check(JSONObject.NULL.equals(marker),"native-only ownership marker remains absent");
            else {
                check("1".equals(marker),"durable ownership marker before key deletion");
                check(storage.loadRecord().hasMigration() && !storage.loadRecord().pending(),"native confirmation before key deletion");
            }
            rememberHash(context,base);
            keys.load(null);
            check(keys.containsAlias(ALIAS) && keys.getKey(ALIAS,null).getEncoded()==null,"real non-exportable key");
            keys.deleteEntry(ALIAS); // Isolated fixture UID only, with intact ciphertext.
            assertReadWriteRefused(storage);
            keys.load(null);
            check(!keys.containsAlias(ALIAS),"lost key not recreated");
            checkHash(context,base);
            checkpoint(context,step);
            return;
        }

        if (step.startsWith("boundary-") || step.equals("key-loss-seed")) {
            check(!keys.containsAlias(ALIAS) && storage.load()==null && !base.exists()
                    && !partial.exists(),"fresh boundary fixture");
            seedLegacy(context);
            if (step.equals("key-loss-seed")) {
                Activity activity=launch(context);
                check(!awaitMigrationState(findWebView(activity),storage,ORIGINAL),"seed native migration pending");
                check(Arrays.equals(ORIGINAL,storage.load()),"seed exact authenticated ciphertext");
                Thread.sleep(6000);
                finishActivity(activity);
                return;
            }

            StorageBoundaryProbe.arm(context,step);
            Activity activity=launch(context);
            WebView web=findWebView(activity);
            boolean nativeProbe=step.equals("boundary-first-write")||step.equals("boundary-native-commit");
            if (nativeProbe) {
                long end=android.os.SystemClock.elapsedRealtime()+45000;
                while(!StorageBoundaryProbe.reached(step)&&android.os.SystemClock.elapsedRealtime()<end)Thread.sleep(100);
                check(StorageBoundaryProbe.reached(step),"native boundary not reached");
            } else {
                awaitTrue(web,"window.__astraStorageProbe==="+JSONObject.quote(step));
            }
            boolean cleanup=step.equals("boundary-cleanup");
            boolean marker=cleanup||step.equals("boundary-marker");
            check("true".equals(evaluate(web,"localStorage.getItem('astra-public-v1')==="+
                    (cleanup?"null":JSONObject.quote(original))+" && localStorage.getItem('astra-native-storage-v1')==="+
                    (marker?"'1'":"null"))),"live legacy and ownership state at boundary");
            keys.load(null);
            check(keys.containsAlias(ALIAS),"real key created");
            if (step.equals("boundary-first-write")) {
                check(!base.exists() && partial.isFile() && partial.length()==32,"actual incomplete first envelope");
                rememberHash(context,partial);
            } else {
                check(base.isFile() && !partial.exists(),"real committed vault");
                if (!nativeProbe) check(Arrays.equals(ORIGINAL,storage.load()),"authenticated bytes at WebView boundary");
                rememberHash(context,base);
            }
            check("true".equals(evaluate(web,"document.querySelector('#app').childElementCount===0")),"startup not yet published");
            checkpoint(context,step);
            return;
        }

        if (step.equals("recover-boundary-first-write")) {
            check(!base.exists() && partial.isFile() && keys.containsAlias(ALIAS),"incomplete first write survived death");
            checkHash(context,partial);
            assertReadWriteRefused(storage);
            Activity activity=launch(context);
            WebView web=findWebView(activity);
            awaitTrue(web,"!!document.querySelector('dialog[aria-label=\"Récupération du stockage\"][open]')"
                    +" && localStorage.getItem('astra-public-v1')==="+JSONObject.quote(original)
                    +" && localStorage.getItem('astra-native-storage-v1')===null");
            // Observe the actual explicit export bytes without creating a download.
            check("true".equals(evaluate(web,"(()=>{const d=document.querySelector('dialog[aria-label=\"Récupération du stockage\"]');"
                    +"const b=[...d.querySelectorAll('button')].find(x=>x.textContent.startsWith('Exporter une copie'));"
                    +"if(!b)return false;const make=URL.createObjectURL.bind(URL);"
                    +"URL.createObjectURL=blob=>{blob.text().then(t=>window.__astraRecoveryExport=t);return make(blob)};"
                    +"HTMLAnchorElement.prototype.click=function(){};b.click();return true})()")),"explicit recovery export offered");
            awaitTrue(web,"window.__astraRecoveryExport==="+JSONObject.quote(original));
            checkHash(context,partial);
            check(!base.exists() && keys.containsAlias(ALIAS),"no silent reset after first write");
            finishActivity(activity);
            return;
        }

        if (step.equals("recover-key-loss") || step.equals("recover-key-loss-native")) {
            boolean nativeOnly=step.equals("recover-key-loss-native");
            check(!keys.containsAlias(ALIAS) && base.isFile(),"lost key and intact ciphertext survived death");
            checkHash(context,base);
            assertReadWriteRefused(storage);
            Activity activity=launch(context);
            WebView web=findWebView(activity);
            try {
                awaitTrue(web,"!!document.querySelector('dialog[aria-label=\"Récupération du stockage\"][open]')");
            } catch (AssertionError timeout) {
                // Only boolean diagnostics from the isolated synthetic origin;
                // never return values, snapshot content or keys to the host.
                String diagnostic=evaluate(web,"JSON.stringify({required:window.ASTRA_ENCRYPTED_REQUIRED===true,"
                        +"ready:window.ASTRA_STORAGE_READY===true,bridge:!!window.ASTRA_NATIVE_STORAGE,"
                        +"dialog:!!document.querySelector('dialog[aria-label=\"Récupération du stockage\"][open]'),"
                        +"legacy:localStorage.getItem('astra-public-v1')!==null,"
                        +"marker:localStorage.getItem('astra-native-storage-v1')==='1',"
                        +"published:document.querySelector('#app')?.childElementCount>0})");
                throw new AssertionError("key-loss recovery dialog timeout: "+diagnostic);
            }
            check("true".equals(evaluate(web,"localStorage.getItem('astra-public-v1')===null")),"no plaintext resurrection on key loss");
            check("true".equals(evaluate(web,"localStorage.getItem('astra-native-storage-v1')==="+
                    (nativeOnly?"null":"'1'"))),"ownership marker unchanged on key loss");
            check("true".equals(evaluate(web,"![...document.querySelector('dialog[aria-label=\"Récupération du stockage\"]').querySelectorAll('button')].some(b=>b.textContent.startsWith('Exporter une copie'))")),"no fabricated decrypted export");
            keys.load(null);
            check(!keys.containsAlias(ALIAS),"key not regenerated on startup");
            checkHash(context,base);
            finishActivity(activity);
            return;
        }

        // A committed migration must resume regardless of whether WebView
        // persisted the marker/cleanup before the abrupt process stop.
        check(step.matches("recover-boundary-(native-commit|readback|marker|cleanup)"),"unknown recovery phase");
        check(Arrays.equals(ORIGINAL,storage.load()),"exact surviving authenticated migration bytes");
        checkHash(context,base);
        if(step.equals("recover-boundary-cleanup")) {
            Object legacy=legacyValue(context,false);
            Object marker=webStorageValue(context,false,"astra-native-storage-v1");
            observation="ASTRA_STORAGE_OBSERVATION: actual post-cleanup legacy="+classifyLegacy(legacy)
                    +" marker="+classifyMarker(marker)+"\n";
            // Measure any residue before the actual startup retry. Neither a
            // different legacy state nor an unexpected marker may be ignored.
            check(JSONObject.NULL.equals(legacy)||original.equals(legacy),"unexpected divergent legacy residue");
            check(JSONObject.NULL.equals(marker)||"1".equals(marker),"unexpected ownership marker");
        }
        Activity activity=launch(context);
        awaitMigrationState(findWebView(activity),storage,ORIGINAL);
        check(Arrays.equals(ORIGINAL,storage.load()),"exact recovered records");
        // Metadata may be atomically updated after authenticating the surviving envelope; the payload must not change.
        Thread.sleep(6000);
        finishActivity(activity);
    }

    private static String classifyLegacy(Object observed) {
        if (JSONObject.NULL.equals(observed)) return "absent";
        return new String(ORIGINAL,StandardCharsets.UTF_8).equals(observed) ? "identical" : "different";
    }

    private static String classifyMarker(Object observed) {
        if (JSONObject.NULL.equals(observed)) return "absent";
        return "1".equals(observed) ? "present" : "unexpected";
    }

    private static void assertReadWriteRefused(AndroidEncryptedStorage storage) throws Exception {
        try { storage.load(); throw new AssertionError("unreadable vault accepted"); }
        catch (IOException | GeneralSecurityException expected) { /* fail closed */ }
        try { storage.replace(null,NEXT); throw new AssertionError("unreadable vault overwritten"); }
        catch (IOException | GeneralSecurityException expected) { /* fail closed */ }
    }

    private static void rememberHash(Context context,File file) throws Exception {
        try(FileOutputStream output=new FileOutputStream(new File(context.getFilesDir(),"boundary.sha256"))){
            output.write(MessageDigest.getInstance("SHA-256").digest(java.nio.file.Files.readAllBytes(file.toPath())));
            output.getFD().sync();
        }
    }

    private static void checkHash(Context context,File file) throws Exception {
        byte[] expected=java.nio.file.Files.readAllBytes(new File(context.getFilesDir(),"boundary.sha256").toPath());
        check(Arrays.equals(expected,MessageDigest.getInstance("SHA-256").digest(
                java.nio.file.Files.readAllBytes(file.toPath()))),"ciphertext or partial artifact changed");
    }

    private boolean awaitMigrationState(WebView web,AndroidEncryptedStorage storage,byte[] expected) throws Exception {
        String pending="!!document.querySelector('dialog[aria-label=\"Migration du stockage en attente\"][open]')";
        awaitTrue(web,"window.ASTRA_ENCRYPTED_REQUIRED===true && localStorage.getItem('astra-native-storage-v1')==='1' && localStorage.getItem('astra-public-v1')===null && ("+pending+" || document.querySelector('#app').childElementCount>0)");
        EncryptedStateVault.Record record=storage.loadRecord();
        check(record.hasMigration() && Arrays.equals(expected,record.bytes()),"exact authenticated migrated payload");
        if(record.pending()){
            check("true".equals(evaluate(web,pending+" && document.querySelector('#app').childElementCount===0")),"pending blocks UI publication");
            try { storage.replace(expected,NEXT); throw new AssertionError("pending native write accepted"); }
            catch(IOException refused) { /* Native gate, not only the UI. */ }
            check(Arrays.equals(expected,storage.load()),"blocked write preserved payload");
            return false;
        }
        awaitMigrated(web,new JSONObject(new String(expected,StandardCharsets.UTF_8)).getString("appearance"));
        return true;
    }

    private void awaitMigrated(WebView web,String theme) throws Exception {
        awaitTrue(web,"window.ASTRA_ENCRYPTED_REQUIRED===true && localStorage.getItem('astra-native-storage-v1')==='1' && localStorage.getItem('astra-public-v1')===null && document.querySelector('#app').childElementCount>0 && document.documentElement.dataset.astraTheme==="+JSONObject.quote(theme));
    }

    private static void checkpoint(Context context,String step) throws Exception {
        File marker=new File(context.getFilesDir(),"crash-"+step+".ready");
        check(!marker.exists(),"stale checkpoint");
        try(FileOutputStream output=new FileOutputStream(marker)){
            output.write((step+":"+android.os.Process.myPid()).getBytes(StandardCharsets.US_ASCII));
            output.getFD().sync();
        }
        // Do not call finish(), close the Activity or complete the AtomicFile.
        Thread.sleep(120000);
        throw new AssertionError("host did not stop process");
    }

    private Activity launch(Context context) {
        return launch(context,false);
    }
    private Activity launch(Context context,boolean freshTask) {
        Intent intent=new Intent(Intent.ACTION_MAIN).setClassName(context,MainActivity.class.getName())
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        // A live/recent launcher task otherwise gets reused, and startActivitySync
        // waits for a new Activity event that never arrives. Only the independent
        // post-restart verification requests a fresh task; normal probes are unchanged.
        if(freshTask) intent.addFlags(Intent.FLAG_ACTIVITY_MULTIPLE_TASK);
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
