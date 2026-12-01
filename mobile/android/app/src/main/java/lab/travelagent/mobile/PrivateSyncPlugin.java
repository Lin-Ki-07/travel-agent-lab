package lab.travelagent.mobile;

import androidx.activity.result.ActivityResult;
import com.getcapacitor.annotation.ActivityCallback;
import com.journeyapps.barcodescanner.ScanOptions;
import com.journeyapps.barcodescanner.ScanIntentResult;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.JSObject;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@CapacitorPlugin(name = "PrivateSync")
public class PrivateSyncPlugin extends Plugin {
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private SyncClient client;
    private String address, pem, pin;

    private boolean scanning;

    @PluginMethod
    public void scanPairCode(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            if (scanning) { call.reject("扫码已打开"); return; }
            scanning = true;
            try {
                ScanOptions options = new ScanOptions();
                options.setDesiredBarcodeFormats(ScanOptions.QR_CODE);
                options.setPrompt("扫描电脑配对页上的二维码；返回键取消");
                options.setBeepEnabled(false);
                options.setBarcodeImageEnabled(false);
                options.setOrientationLocked(false);
                options.setCaptureActivity(PairCaptureActivity.class);
                startActivityForResult(call, options.createScanIntent(getContext()), "pairCodeScanned");
            } catch (Exception error) {
                scanning = false;
                call.reject("无法打开相机，请检查相机权限后重试。");
            }
        });
    }

    @ActivityCallback
    private void pairCodeScanned(PluginCall call, ActivityResult activityResult) {
        scanning = false;
        if (call == null) return;
        ScanIntentResult scan = ScanIntentResult.parseActivityResult(activityResult.getResultCode(), activityResult.getData());
        String contents = scan.getContents();
        JSObject result = new JSObject();
        if (contents == null) {
            result.put("cancelled", true);
        } else if (contents.length() > 24000) {
            call.reject("二维码内容过大，请扫描电脑配对码。"); return;
        } else {
            result.put("cancelled", false);
            result.put("text", contents);
        }
        call.resolve(result);
    }

    @PluginMethod
    public void restore(PluginCall call) {
        worker.execute(() -> {
            try {
                var data=new ComputerIdentity(getContext()).read();
                boolean restored=false;
                if(data!=null){
                    SyncClient next=new SyncClient(getContext(),data.getString("address"),data.getString("certificatePem"),data.getString("confirmedSha256"));
                    if(next.hasCredential()) {client=next;restored=true;}
                }
                JSObject result=new JSObject();result.put("configured",restored);call.resolve(result);
            }catch(Exception error){client=null;call.reject("电脑身份已过期或无法恢复，请重新配对；本地行程仍保留。");}
        });
    }

    @PluginMethod
    public void configure(PluginCall call) {
        worker.execute(() -> {
            try {
                SyncClient next = new SyncClient(getContext(), call.getString("address"),
                    call.getString("certificatePem"), call.getString("confirmedSha256"));
                client = next;
                address=call.getString("address"); pem=call.getString("certificatePem"); pin=call.getString("confirmedSha256");
                call.resolve();
            } catch (Exception error) { call.reject("电脑身份配置无效，请重新核对证书和地址。"); }
        });
    }

    @PluginMethod
    public void pair(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                client.pair(call.getString("secret"));
                new ComputerIdentity(getContext()).save(address,pem,pin);
                call.resolve();
            } catch (Exception error) { call.reject(pairFailure(error)); }
        });
    }

    @PluginMethod
    public void sample(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                var sample = client.sample();
                JSObject result = new JSObject();
                result.put("title", sample.getString("title"));
                result.put("description", sample.getString("description"));
                call.resolve(result);
            } catch (Exception error) { call.reject("下载失败，本地资料未修改。请检查连接或重新配对。"); }
        });
    }

    @PluginMethod
    public void download(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                call.resolve(new JSObject(client.download().toString()));
            } catch (Exception error) { call.reject("检查更新失败，本地资料未修改。"); }
        });
    }

    @PluginMethod
    public void collection(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                call.resolve(new JSObject(client.collection().toString()));
            } catch (Exception error) { call.reject("行程检查失败，请保持USB连接并确认电脑服务已启动；必要时重新扫码。本地资料保留。"); }
        });
    }

    @PluginMethod
    public void selected(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                call.resolve(new JSObject(client.selected().toString()));
            } catch (Exception error) { call.reject("所选行程下载失败，原本地资料保留。"); }
        });
    }

    @PluginMethod
    public void upload(PluginCall call) {
        worker.execute(() -> {
            try {
                if (client == null) throw new IllegalStateException();
                call.resolve(new JSObject(client.upload(call.getString("baseRevision"), call.getString("requestId"),
                    call.getString("time"), call.getString("description")).toString()));
            } catch (Exception error) { call.reject("上传未确认，保留本地修改；请检查更新后重试。"); }
        });
    }

    @PluginMethod
    public void disconnect(PluginCall call) {
        worker.execute(() -> {
            try {
                new CredentialVault(getContext()).clear();
                new ComputerIdentity(getContext()).clear();
                client = null;
                call.resolve();
            } catch (Exception error) { call.reject("清除配对失败，请重开应用后重试。"); }
        });
    }

    private String pairFailure(Exception error) {
        Throwable cause=error;
        while(cause!=null){
            if(cause instanceof java.net.SocketTimeoutException || cause instanceof java.net.ConnectException
                    || cause instanceof java.net.NoRouteToHostException)
                return "连接电脑超时或被阻挡。请检查热点连接与电脑防火墙；尚未配对，也未检查更新。";
            if(cause instanceof javax.net.ssl.SSLException || cause instanceof java.security.cert.CertificateException)
                return "电脑证书验证失败。请重新核对当前电脑的配对文件与指纹。";
            cause=cause.getCause();
        }
        return "配对未完成：配对窗口可能已过期或配对码已使用，请在电脑重新生成。";
    }

    @Override
    protected void handleOnDestroy() { worker.shutdown(); }
}
