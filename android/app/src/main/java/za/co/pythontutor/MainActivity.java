package za.co.pythontutor;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import androidx.webkit.WebViewAssetLoader;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;

import org.json.JSONObject;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/** The web app's screens in a WebView, with Python running natively (Chaquopy). */
public class MainActivity extends Activity {
    private static final String HOST = "appassets.androidplatform.net";
    private static final int PICK_FILES = 1;

    private final ExecutorService python = Executors.newSingleThreadExecutor();
    private final AtomicInteger jobs = new AtomicInteger();
    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;
    private PyObject runner;
    private ValueCallback<Uri[]> picking;

    /** Called by Python (from its own thread) to send a message to the page. */
    public class Listener {
        public void post(String json) {
            ui.post(() -> web.evaluateJavascript(
                    "window.__nativeMessage && window.__nativeMessage(" + JSONObject.quote(json) + ")", null));
        }
    }

    /** What the page can call: window.AndroidPython (only our own pages are ever loaded). */
    public class Bridge {
        @JavascriptInterface
        public void post(String json) {
            jobs.incrementAndGet();
            python.execute(() -> {
                try {
                    runner().callAttr("handle", json);
                } finally {
                    jobs.decrementAndGet();
                }
            });
        }

        @JavascriptInterface
        public void input(String text) {
            runner().callAttr("send_input", text);
        }

        @JavascriptInterface
        public void interrupt() {
            runner().callAttr("interrupt");
        }

        /** The page gave up waiting. If Python still won't stop, restart the whole app. */
        @JavascriptInterface
        public void terminate() {
            runner().callAttr("interrupt");
            ui.postDelayed(() -> {
                if (jobs.get() > 0) {
                    Intent again = getPackageManager().getLaunchIntentForPackage(getPackageName());
                    startActivity(Intent.makeRestartActivityTask(again.getComponent()));
                    Runtime.getRuntime().exit(0);
                }
            }, 2000);
        }

        @JavascriptInterface
        public void save(String name, String text) {
            File folder = hasFileAccess()
                    ? Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
                    : getExternalFilesDir(null);
            String safe = new File(name).getName();
            int dot = safe.lastIndexOf('.');
            String stem = dot > 0 ? safe.substring(0, dot) : safe;
            String ext = dot > 0 ? safe.substring(dot) : "";
            File file = new File(folder, safe);
            for (int n = 2; file.exists(); n++) file = new File(folder, stem + "_" + n + ext);
            String message;
            try (OutputStream out = new FileOutputStream(file)) {
                out.write(text.getBytes(StandardCharsets.UTF_8));
                message = "Saved to " + file.getAbsolutePath();
            } catch (IOException e) {
                message = "Could not save: " + e.getMessage();
            }
            String shown = message;
            ui.post(() -> Toast.makeText(MainActivity.this, shown, Toast.LENGTH_LONG).show());
        }
    }

    private synchronized PyObject runner() {
        if (runner == null) {
            File zip = new File(getFilesDir(), "python.zip");
            try (InputStream in = getAssets().open("www/python.zip");
                 OutputStream out = new FileOutputStream(zip)) {
                byte[] buffer = new byte[65536];
                for (int n; (n = in.read(buffer)) > 0; ) out.write(buffer, 0, n);
            } catch (IOException e) {
                throw new IllegalStateException(e);
            }
            runner = Python.getInstance().getModule("android_runner");
            runner.callAttr("setup", new Listener(), getFilesDir().getAbsolutePath(), zip.getAbsolutePath());
        }
        return runner;
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        setContentView(web);

        WebSettings settings = web.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);

        WebViewAssetLoader assets = new WebViewAssetLoader.Builder()
                .addPathHandler("/", new WebViewAssetLoader.AssetsPathHandler(this))
                .build();
        web.setWebViewClient(new WebViewClient() {
            @Override
            public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
                return assets.shouldInterceptRequest(request.getUrl());
            }

            @Override
            public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
                if (HOST.equals(request.getUrl().getHost())) return false;
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, request.getUrl()));
                } catch (ActivityNotFoundException ignored) {
                    // no browser on this phone
                }
                return true;
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (picking != null) picking.onReceiveValue(null);
                picking = callback;
                Intent pick = new Intent(Intent.ACTION_GET_CONTENT)
                        .addCategory(Intent.CATEGORY_OPENABLE)
                        .setType("*/*")
                        .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
                try {
                    startActivityForResult(pick, PICK_FILES);
                } catch (ActivityNotFoundException e) {
                    picking = null;
                    return false;
                }
                return true;
            }
        });
        web.addJavascriptInterface(new Bridge(), "AndroidPython");
        web.loadUrl("https://" + HOST + "/www/index.html");
        askForFileAccess();
    }

    private boolean hasFileAccess() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) return Environment.isExternalStorageManager();
        return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
    }

    private void askForFileAccess() {
        if (hasFileAccess()) return;
        new AlertDialog.Builder(this)
                .setTitle("Allow access to your files?")
                .setMessage("This lets your Python programs work with files on this phone, such as your "
                        + "Downloads folder. A program can also change or delete those files, so only run "
                        + "code you trust.")
                .setPositiveButton("Allow", (dialog, which) -> openFileAccess())
                .setNegativeButton("Not now", null)
                .show();
    }

    private void openFileAccess() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.R) {
            requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, 1);
            return;
        }
        try {
            startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                    Uri.parse("package:" + getPackageName())));
        } catch (ActivityNotFoundException e) {
            startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request != PICK_FILES || picking == null) return;
        Uri[] uris = null;
        if (result == RESULT_OK && data != null) {
            if (data.getClipData() != null) {
                uris = new Uri[data.getClipData().getItemCount()];
                for (int i = 0; i < uris.length; i++) uris[i] = data.getClipData().getItemAt(i).getUri();
            } else if (data.getData() != null) {
                uris = new Uri[]{data.getData()};
            }
        }
        picking.onReceiveValue(uris);
        picking = null;
    }

    @Override
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }
}
