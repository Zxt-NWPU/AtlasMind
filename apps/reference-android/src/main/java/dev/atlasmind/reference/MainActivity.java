package dev.atlasmind.reference;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.*;
import org.json.JSONObject;

public class MainActivity extends Activity {
    private static final String HOME = "http://127.0.0.1:18762/";
    private WebView page;
    private ValueCallback<Uri[]> files;
    private PermissionRequest recording;
    private final Handler main = new Handler(Looper.getMainLooper());
    private String reminderAccount;
    private String reminderCoach;
    private boolean remindersSynced;
    private final Runnable pollReminders = new Runnable() {
        @Override public void run() {
            refreshReminders();
            main.postDelayed(this, 15000);
        }
    };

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
        page.addJavascriptInterface(new DeviceReminderBridge(), "AtlasDevice");
        PracticeReminder.createChannel(this);
        page.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                refreshReminders();
            }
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
                    retry.setText("重新连接");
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
                java.util.LinkedHashSet<String> types = new java.util.LinkedHashSet<>();
                for (String group : params.getAcceptTypes()) {
                    for (String part : group.split(",")) {
                        String type = part.trim().toLowerCase(java.util.Locale.ROOT);
                        if (type.startsWith(".")) {
                            type = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(type.substring(1));
                        }
                        if (type != null && type.contains("/")) types.add(type);
                    }
                }
                // Some document providers only expose CSV and Markdown as plain text.
                if (types.contains("application/pdf")) types.add("text/plain");
                if (!types.isEmpty()) pick.putExtra(Intent.EXTRA_MIME_TYPES, types.toArray(new String[0]));
                pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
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
        processReminderIntent(getIntent());
    }

    private void refreshReminders() {
        if (page == null || !HOME.equals(page.getUrl()) ||
            (!PracticeReminder.enabled(this) && reminderCoach == null)) return;
        page.evaluateJavascript(
            "if (typeof api === 'function' && typeof token !== 'undefined') {" +
            "if (!token) AtlasDevice.sync('{}');" +
            "else api('device-reminders').then(plan => AtlasDevice.sync(JSON.stringify(plan))).catch(() => {});" +
            "}", null);
    }

    private final class DeviceReminderBridge {
        @JavascriptInterface public void sync(String data) {
            runOnUiThread(() -> {
                if (page == null || !HOME.equals(page.getUrl()) || data == null || data.length() > 30000) return;
                PracticeReminder.replace(MainActivity.this, data, !remindersSynced);
                remindersSynced = true;
                if (reminderCoach == null) return;
                try {
                    String account = new JSONObject(data).optString("account");
                    if (account.isEmpty()) return;
                    if (account.equals(reminderAccount)) {
                        page.evaluateJavascript(
                            "if (typeof account !== 'undefined' && account && typeof enter === 'function' " +
                            "&& account.coaches.some(c => c.id === " + JSONObject.quote(reminderCoach) +
                            ")) enter(" + JSONObject.quote(reminderCoach) + ");", null);
                    }
                    reminderCoach = null;
                } catch (org.json.JSONException ignored) { }
            });
        }
    }

    private void processReminderIntent(Intent intent) {
        if (PracticeReminder.SETTINGS.equals(intent.getAction())) {
            boolean enabled = PracticeReminder.enabled(this);
            new AlertDialog.Builder(this).setTitle("练习提醒")
                .setMessage(enabled ? "关闭此设备的练习提醒？" : "在此设备接收已约定练习的提醒？")
                .setNegativeButton("取消", null)
                .setPositiveButton(enabled ? "关闭" : "开启", (dialog, which) -> {
                    if (enabled) PracticeReminder.enable(this, false);
                    else if (Build.VERSION.SDK_INT >= 33 &&
                        checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                        requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 9);
                    } else {
                        PracticeReminder.enable(this, true);
                        refreshReminders();
                    }
                }).show();
        } else if (PracticeReminder.OPEN.equals(intent.getAction())) {
            String owner = intent.getStringExtra("account");
            String coach = intent.getStringExtra("coach");
            if (owner != null && owner.matches("[a-f0-9]{64}") && coach != null && coach.matches("[a-f0-9]{32}")) {
                reminderAccount = owner;
                reminderCoach = coach;
                refreshReminders();
            }
        }
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        processReminderIntent(intent);
    }

    @Override protected void onResume() {
        super.onResume();
        main.removeCallbacks(pollReminders);
        main.post(pollReminders);
    }

    @Override protected void onPause() {
        main.removeCallbacks(pollReminders);
        super.onPause();
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code, names, grants);
        if (code == 9 && grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) {
            PracticeReminder.enable(this, true);
            refreshReminders();
        }
        if (code == 8 && recording != null) {
            if (grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED) recording.grant(recording.getResources());
            else recording.deny();
            recording = null;
        }
    }
    @Override protected void onActivityResult(int code, int status, Intent data) {
        if (code == 7 && files != null) {
            java.util.ArrayList<Uri> selected = new java.util.ArrayList<>();
            if (status == RESULT_OK && data != null) {
                android.content.ClipData clips = data.getClipData();
                int count = clips == null ? 1 : clips.getItemCount();
                for (int i = 0; i < count; i++) {
                    Uri uri = clips == null ? data.getData() : clips.getItemAt(i).getUri();
                    if (uri != null && "content".equals(uri.getScheme())) selected.add(uri);
                }
            }
            files.onReceiveValue(selected.isEmpty() ? null : selected.toArray(new Uri[0]));
            files = null;
        }
    }
    @Override public void onBackPressed() {
        page.evaluateJavascript("window.backInAtlas ? backInAtlas() : false", result -> {
            if (!"true".equals(result)) moveTaskToBack(true);
        });
    }
    @Override protected void onDestroy() {
        main.removeCallbacks(pollReminders);
        page.destroy();
        page = null;
        super.onDestroy();
    }
}
