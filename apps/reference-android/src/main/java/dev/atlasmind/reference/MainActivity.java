package dev.atlasmind.reference;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import java.util.UUID;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.provider.CalendarContract;
import android.widget.Toast;
import android.util.Base64;
import java.io.OutputStream;
import android.os.Bundle;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.*;
import org.json.JSONObject;

// One opt-in lesson at a time. The notification URI contains only a random nonce.
// Keep this companion in the same source unit for the standalone Android shell.
final class LessonNotice {
    private static final String CHANNEL = "atlas.lesson";
    private static final String OPEN = "dev.atlasmind.action.RESUME_LESSON";
    private static final int ID = 21735;
    private final Activity host;
    private final SharedPreferences prefs;
    private final NotificationManager manager;
    private boolean clicked;
    volatile String approved, waiting;

    LessonNotice(Activity owner) {
        host = owner;
        prefs = owner.getSharedPreferences(CHANNEL, Activity.MODE_PRIVATE);
        manager = owner.getSystemService(NotificationManager.class);
    }
    static boolean valid(String s) { return s != null && s.matches("[0-9a-f]{32}"); }
    private boolean live() {
        long now = SystemClock.elapsedRealtime();
        return now >= prefs.getLong("since", Long.MAX_VALUE) && now < prefs.getLong("until", 0)
            && System.currentTimeMillis() < prefs.getLong("wall", 0);
    }
    synchronized boolean receive(Intent intent) {
        if (!OPEN.equals(intent.getAction()) || !live() || intent.getData() == null ||
            !intent.getData().toString().equals(prefs.getString("uri", ""))) return false;
        prefs.edit().remove("uri").apply();
        clicked = true;
        return true;
    }
    synchronized String read() {
        if (!live()) {
            if (prefs.contains("activity")) clear();
            return "{}";
        }
        JSONObject data = new JSONObject();
        try {
            data.put("activity", prefs.getString("activity", ""));
            data.put("coach", prefs.getString("coach", ""));
            data.put("revision", prefs.getLong("revision", -1));
            data.put("open", clicked);
        } catch (org.json.JSONException ignored) { return "{}"; }
        clicked = false;
        return data.toString();
    }
    synchronized void clear() {
        approved = waiting = null;
        clicked = false;
        prefs.edit().clear().apply();
        manager.cancel(ID);
    }
    synchronized boolean publish(String coach, String id, int round, long revision, long ttl) {
        if (!valid(coach) || !valid(id) || ttl <= 0 || ttl > 900000 || round < 1 ||
            round > 999 || revision < 0 || !manager.areNotificationsEnabled()) return false;
        boolean same = id.equals(prefs.getString("activity", "")) && coach.equals(prefs.getString("coach", ""));
        if (!(same && live()) && !id.equals(approved)) return false;
        if (same && revision < prefs.getLong("revision", -1)) return false;
        approved = null;
        long now = SystemClock.elapsedRealtime();
        if (same && live() && revision == prefs.getLong("revision", -1))
            ttl = Math.min(ttl, prefs.getLong("until", 0) - now);
        if (ttl <= 0) return false;
        NotificationChannel channel = new NotificationChannel(CHANNEL, "小课续练", NotificationManager.IMPORTANCE_LOW);
        channel.setShowBadge(false);
        manager.createNotificationChannel(channel);
        if (manager.getNotificationChannel(CHANNEL).getImportance() == NotificationManager.IMPORTANCE_NONE) return false;
        String uri = "atlasmind://lesson/" + UUID.randomUUID();
        Intent open = new Intent(host, host.getClass()).setAction(OPEN).setData(Uri.parse(uri))
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP);
        PendingIntent tap = PendingIntent.getActivity(host, ID, open,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_ONE_SHOT);
        Notification notice = new Notification.Builder(host, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setContentTitle("练习中 · 第 " + round + " 问").setContentText("返回原题")
            .setContentIntent(tap).setVisibility(Notification.VISIBILITY_SECRET)
            .setOnlyAlertOnce(true).setOngoing(true).setTimeoutAfter(ttl).build();
        try { manager.notify(ID, notice); }
        catch (SecurityException ignored) { return false; }
        prefs.edit().putString("activity", id).putString("coach", coach).putString("uri", uri)
            .putLong("revision", revision).putLong("since", now).putLong("until", now + ttl)
            .putLong("wall", System.currentTimeMillis() + ttl).apply();
        return true;
    }
}

public class MainActivity extends Activity {
    private static final String HOME = "http://127.0.0.1:18762/";
    private WebView page;
    private String reading;
    private boolean pageReady;
    private boolean freshLaunch;
    private boolean deliveringReading;
    private LessonNotice lessonNotice;
    private ValueCallback<Uri[]> files;
    private PermissionRequest recording;
    private byte[] reviewFile;
    private final Handler main = new Handler(Looper.getMainLooper());
    private ReminderTap pendingReminder;
    private volatile int reminderGeneration;
    private boolean remindersSynced;
    private final Runnable pollReminders = new Runnable() {
        @Override public void run() {
            refreshReminders();
            main.postDelayed(this, 15000);
        }
    };

    @Override public void onCreate(Bundle saved) {
        freshLaunch = saved == null;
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
        lessonNotice = new LessonNotice(this);
        page.addJavascriptInterface(new DeviceReminderBridge(), "AtlasDevice");
        PracticeReminder.createChannel(this);
        page.setWebViewClient(new WebViewClient() {
            @Override public void onPageFinished(WebView view, String url) {
                pageReady = HOME.equals(url);
                if (!pageReady) cancelPendingReminder();
                deliverReading();
                openPendingReminder();
                refreshReminders();
            }
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest req) {
                Uri url = req.getUrl();
                if (!req.isForMainFrame()) return !"about".equals(url.getScheme());
                if (HOME.equals(url.toString())) return false;
                if (req.hasGesture() && ("https".equals(url.getScheme()) || "http".equals(url.getScheme()))) {
                    Intent browser = new Intent(Intent.ACTION_VIEW, url);
                    try {
                        startActivity(browser);
                    } catch (android.content.ActivityNotFoundException | SecurityException e) {
                        Toast.makeText(MainActivity.this, "无法打开链接", Toast.LENGTH_SHORT).show();
                    }
                }
                return true;
            }
            @Override public void onReceivedError(WebView view, WebResourceRequest req, WebResourceError err) {
                if (req.isForMainFrame()) {
                    pageReady = false;
                    cancelPendingReminder();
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
        if (!receiveReading(getIntent(), freshLaunch)) processReminderIntent(getIntent());
    }

    private void cancelPendingReminder() {
        pendingReminder = null;
        reminderGeneration++;
    }

    private void openPendingReminder() {
        if (pendingReminder == null || !pageReady) return;
        ReminderTap tap = pendingReminder;
        pendingReminder = null;
        if (reading != null || deliveringReading || page == null || !HOME.equals(page.getUrl())
                || !PracticeReminder.allowed(this)) return;
        // The page owns the selection dialog after deliverReading() completes.
        page.evaluateJavascript("if (!document.querySelector('dialog.readingImport')) {"
            + tap.script(reminderGeneration) + "}", null);
    }

    private void refreshReminders() {
        if (page == null || !HOME.equals(page.getUrl()) || !PracticeReminder.enabled(this)) return;
        page.evaluateJavascript(
            "if (typeof api === 'function' && typeof token !== 'undefined') {" +
            "if (!token) AtlasDevice.sync('{}');" +
            "else { const owner=token; api('device-reminders').then(plan => {" +
            "if(owner===token && owner===localStorage.atlasToken) AtlasDevice.sync(JSON.stringify(plan));" +
            "}).catch(() => {}); }" +
            "}", null);
    }

    private void lessonEvent(String event, String id) {
        WebView target = page;
        if (target != null && HOME.equals(target.getUrl())) {
            if ("approved".equals(event)) lessonNotice.approved = id;
            target.evaluateJavascript("window.lessonNotices?.event(" + JSONObject.quote(event)
                + "," + JSONObject.quote(id) + ")", null);
        }
    }

    private final class DeviceReminderBridge {
        @JavascriptInterface public void saveReview(String ext, String encoded) {
            saveReviewFile(ext, encoded, null);
        }
        @JavascriptInterface public void saveReviewNamed(String ext, String encoded, String filename) {
            saveReviewFile(ext, encoded, filename);
        }
        private void saveReviewFile(String ext, String encoded, String filename) {
            runOnUiThread(() -> {
                if (page == null || !HOME.equals(page.getUrl()) || reviewFile != null ||
                    ext == null || !ext.matches("apkg|txt|ics|png") || encoded == null) return;
                boolean image = ext.equals("png");
                if (encoded.length() > (image ? 4000000 : 300000)) {
                    Toast.makeText(MainActivity.this, "文件过大，无法保存", Toast.LENGTH_SHORT).show();
                    return;
                }
                try {
                    byte[] content = Base64.decode(encoded, Base64.NO_WRAP);
                    if (image) {
                        android.graphics.BitmapFactory.Options info = new android.graphics.BitmapFactory.Options();
                        info.inJustDecodeBounds = true;
                        android.graphics.BitmapFactory.decodeByteArray(content, 0, content.length, info);
                        if (!"image/png".equals(info.outMimeType) || info.outWidth != 1080 || info.outHeight != 1440) {
                            Toast.makeText(MainActivity.this, "分享卡格式有误", Toast.LENGTH_SHORT).show();
                            return;
                        }
                    }
                    reviewFile = content;
                    Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    save.addCategory(Intent.CATEGORY_OPENABLE);
                    save.setType(image ? "image/png" : ext.equals("ics") ? "text/calendar" : ext.equals("txt") ? "text/plain" : "application/octet-stream");
                    save.putExtra(Intent.EXTRA_TITLE, reviewFilename(ext, filename));
                    startActivityForResult(save, 11);
                } catch (RuntimeException e) {
                    reviewFile = null;
                    Toast.makeText(MainActivity.this, "无法打开文件选择器", Toast.LENGTH_SHORT).show();
                }
            });
        }
        private String reviewFilename(String ext, String requested) {
            String fallback = "AtlasMind." + ext;
            if (requested == null || requested.length() > 64 || !requested.endsWith("." + ext)) return fallback;
            String basename = requested.substring(0, requested.length() - ext.length() - 1);
            if (basename.trim().isEmpty() || basename.length() > 48 ||
                basename.equals(".") || basename.equals("..") ||
                !basename.matches("[\\p{L}\\p{N} _()-]+")) return fallback;
            return basename + "." + ext;
        }
        @JavascriptInterface public void editReview(String title, long start, long end) {
            runOnUiThread(() -> {
                long now = System.currentTimeMillis();
                if (page == null || !HOME.equals(page.getUrl()) || title == null || title.length() > 160 ||
                    start <= now || start > now + 62L * 86400000 || end <= start || end - start > 7200000) return;
                try {
                    startActivity(new Intent(Intent.ACTION_INSERT, CalendarContract.Events.CONTENT_URI)
                        .putExtra(CalendarContract.Events.TITLE, title)
                        .putExtra(CalendarContract.EXTRA_EVENT_BEGIN_TIME, start)
                        .putExtra(CalendarContract.EXTRA_EVENT_END_TIME, end));
                } catch (RuntimeException e) {
                    Toast.makeText(MainActivity.this, "无法打开日历，请保存日历文件", Toast.LENGTH_SHORT).show();
                }
            });
        }
        @JavascriptInterface public String lessonState() {
            return lessonNotice.read();
        }
        @JavascriptInterface public void allowLesson(String id) {
            runOnUiThread(() -> {
                if (page == null || !HOME.equals(page.getUrl()) || !LessonNotice.valid(id)) return;
                new AlertDialog.Builder(MainActivity.this).setTitle("在通知栏保留本次练习？")
                    .setNegativeButton("取消", (dialog, which) -> lessonEvent("cancel", id))
                    .setOnCancelListener(dialog -> lessonEvent("cancel", id))
                    .setPositiveButton("开启", (dialog, which) -> {
                        if (Build.VERSION.SDK_INT >= 33 &&
                            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                            lessonNotice.waiting = id;
                            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 10);
                        } else lessonEvent("approved", id);
                    }).show();
            });
        }
        @JavascriptInterface public boolean showLesson(String coach, String id, int round, long revision, long ttl) {
            return lessonNotice.publish(coach, id, round, revision, ttl);
        }
        @JavascriptInterface public void clearLesson() { lessonNotice.clear(); }
        @JavascriptInterface public boolean practiceAllowed(int generation, long due) {
            return generation == reminderGeneration && ReminderTap.today(due, System.currentTimeMillis())
                && PracticeReminder.allowed(MainActivity.this);
        }
        @JavascriptInterface public void sync(String data) {
            runOnUiThread(() -> {
                if (page == null || !HOME.equals(page.getUrl()) || data == null || data.length() > 30000) return;
                PracticeReminder.replace(MainActivity.this, data, !remindersSynced);
                remindersSynced = true;
            });
        }
    }

    private void processReminderIntent(Intent intent) {
        cancelPendingReminder();
        if (lessonNotice != null && lessonNotice.receive(intent)) {
            lessonEvent("open", "");
            return;
        }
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
            pendingReminder = PracticeReminder.takeTap(this, intent);
            openPendingReminder();
        }
    }

    // Text stays in memory until the local document accepts it. No clipboard or URI grants.
    private boolean receiveReading(Intent intent, boolean fresh) {
        if (intent == null) return false;
        String action = intent.getAction();
        boolean selected = Intent.ACTION_PROCESS_TEXT.equals(action);
        if (!selected && !Intent.ACTION_SEND.equals(action)) return false;
        // Invalidate both queued clicks and in-flight plan requests before accepting text.
        cancelPendingReminder();
        if (selected) setResult(RESULT_CANCELED);
        setIntent(new Intent(this, getClass()));
        if (!fresh || !"text/plain".equals(intent.getType())
                || (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return true;
        CharSequence raw;
        try {
            raw = intent.getCharSequenceExtra(selected ? Intent.EXTRA_PROCESS_TEXT : Intent.EXTRA_TEXT);
        } catch (RuntimeException invalid) {
            return true;
        }
        if (raw == null || raw.length() > 7600 || raw.toString().trim().isEmpty()) {
            Toast.makeText(this, "请选择 1 至 7600 个字符", Toast.LENGTH_SHORT).show();
        } else if (reading != null) {
            Toast.makeText(this, "请先处理上次选文", Toast.LENGTH_SHORT).show();
        } else {
            reading = raw.toString();
            deliverReading();
        }
        return true;
    }

    private void deliverReading() {
        if (reading == null || deliveringReading || !pageReady || page == null) return;
        String url = page.getUrl();
        if (url == null || !(HOME.equals(url) || url.startsWith(HOME + "#"))) return;
        deliveringReading = true;
        page.evaluateJavascript("window.AtlasReading?.receive(" + JSONObject.quote(reading) + ")", result -> {
            deliveringReading = false;
            reading = null;
            if ("false".equals(result) && !isFinishing())
                Toast.makeText(this, "请先处理上次选文", Toast.LENGTH_SHORT).show();
        });
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (!receiveReading(intent, true)) processReminderIntent(intent);
    }

    @Override protected void onResume() {
        super.onResume();
        main.removeCallbacks(pollReminders);
        main.post(pollReminders);
    }

    @Override protected void onPause() {
        cancelPendingReminder();
        main.removeCallbacks(pollReminders);
        super.onPause();
    }
    @Override public void onRequestPermissionsResult(int code, String[] names, int[] grants) {
        super.onRequestPermissionsResult(code, names, grants);
        if (code == 10 && lessonNotice != null && lessonNotice.waiting != null) {
            String id = lessonNotice.waiting;
            lessonNotice.waiting = null;
            lessonEvent(grants.length > 0 && grants[0] == PackageManager.PERMISSION_GRANTED
                ? "approved" : "denied", id);
        }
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
        if (code == 11) {
            byte[] bytes = reviewFile;
            reviewFile = null;
            Uri uri = data == null ? null : data.getData();
            if (status != RESULT_OK || bytes == null || uri == null || !"content".equals(uri.getScheme())) return;
            new Thread(() -> {
                try (OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                    if (out == null) throw new java.io.IOException();
                    out.write(bytes);
                } catch (Exception e) {
                    runOnUiThread(() -> Toast.makeText(this, "文件保存失败，请重试", Toast.LENGTH_SHORT).show());
                    return;
                }
                runOnUiThread(() -> Toast.makeText(this, "文件已保存", Toast.LENGTH_SHORT).show());
            }).start();
            return;
        }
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
        cancelPendingReminder();
        main.removeCallbacks(pollReminders);
        page.destroy();
        page = null;
        super.onDestroy();
    }
}
