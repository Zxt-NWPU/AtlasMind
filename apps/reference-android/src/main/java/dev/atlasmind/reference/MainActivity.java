package dev.atlasmind.reference;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.View;
import android.webkit.*;

public class MainActivity extends Activity {
    private static final String HOME = "http://127.0.0.1:18762/";
    private WebView page;
    private ValueCallback<Uri[]> files;
    private PermissionRequest recording;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        getWindow().setStatusBarColor(Color.WHITE);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR);
        page = new WebView(this);
        setContentView(page);
        WebSettings settings = page.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        page.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri url = req.getUrl();
                if (!req.isForMainFrame()) return !"about".equals(url.getScheme());
                if (HOME.equals(url.toString())) return false;
                if (req.hasGesture() && ("https".equals(url.getScheme()) || "http".equals(url.getScheme()))) {
                    Intent browser = new Intent(Intent.ACTION_VIEW, url);
                    if (browser.resolveActivity(getPackageManager()) != null) startActivity(browser);
                }
                return true;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    android.widget.Button retry = new android.widget.Button(MainActivity.this);
                    retry.setText("连接开发电脑后，点此重新连接");
                    retry.setOnClickListener(v -> { setContentView(page); page.loadUrl(HOME); });
                    setContentView(retry);
                }
            }
        });
        page.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onShowFileChooser(WebView w, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (files != null) files.onReceiveValue(null);
                files = callback;
                Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
                startActivityForResult(pick, 7);
                return true;
            }
            @Override public void onPermissionRequest(PermissionRequest request) {
                String[] resources = request.getResources();
                if (!HOME.equals(request.getOrigin().toString()) || resources.length != 1 ||
                    !PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resources[0]) || recording != null) {
                    request.deny();
                } else if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
                    request.grant(resources);
                } else {
                    recording = request;
                    requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 8);
                }
            }
            @Override public void onPermissionRequestCanceled(PermissionRequest request) {
                if (recording == request) recording = null;
            }
        });
        page.loadUrl(HOME);
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        if (code == 8 && recording != null) {
            if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) recording.grant(recording.getResources());
            else recording.deny();
            recording = null;
        }
    }
    @Override protected void onActivityResult(int code, int status, Intent data) {
        if (code == 7 && files != null) {
            Uri uri = status == RESULT_OK && data != null ? data.getData() : null;
            files.onReceiveValue(uri != null && "content".equals(uri.getScheme()) ? new Uri[]{uri} : null);
            files = null;
        }
    }
    @Override public void onBackPressed() {
        page.evaluateJavascript("window.backInAtlas ? backInAtlas() : false", result -> {
            if (!"true".equals(result)) moveTaskToBack(true);
        });
    }
    @Override protected void onDestroy() {
        page.destroy();
        super.onDestroy();
    }
}
