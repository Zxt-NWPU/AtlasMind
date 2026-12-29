package dev.atlasmind.reader35;

import android.app.Activity;
import android.content.Intent;
import android.content.ContentValues;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

/** Disposable synthetic sender. Android supplies the text-selection toolbar and share sheet. */
public class Reader extends Activity {
    private TextView text;
    private String sample;
    private final android.content.BroadcastReceiver probe = new android.content.BroadcastReceiver() {
        @Override public void onReceive(android.content.Context c, Intent i) {
            int a = text.getSelectionStart(), b = text.getSelectionEnd();
            setResultData(hasWindowFocus() + "," + a + "," + b + "," + text.length());
        }
    };
    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        registerReceiver(probe, new android.content.IntentFilter(getPackageName() + ".PROBE"),
            android.content.Context.RECEIVER_EXPORTED);
        if (getIntent().getBooleanExtra("cleanup", false)) {
            String uri = getPreferences(MODE_PRIVATE).getString("attachment", null);
            if (uri != null) getContentResolver().delete(Uri.parse(uri), null, null);
            getPreferences(MODE_PRIVATE).edit().remove("attachment").apply();
            finish();
            return;
        }
        String mode = getIntent().getStringExtra("mode");
        sample = "「先看分母」\n第二行引用“节拍”，再解释依据。";
        if ("long".equals(mode)) {
            StringBuilder b = new StringBuilder();
            while (b.length() < 7601) b.append("合成材料：先看分母，再比较比例。\n");
            sample = b.substring(0, 7601);
        }
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setPadding(24, 36, 24, 24);
        root.setBackgroundColor(Color.WHITE);
        text = new TextView(this);
        text.setTextColor(Color.BLACK);
        text.setTextSize(20);
        text.setText(sample);
        text.setTextIsSelectable(true);
        text.setGravity(Gravity.TOP | Gravity.START);
        root.addView(text, new LinearLayout.LayoutParams(-1, 0, 1));
        Button share = new Button(this);
        share.setText("分享合成文本");
        share.setOnClickListener(v -> {
            int a = text.getSelectionStart(), b = text.getSelectionEnd();
            String selected = a >= 0 && b > a ? sample.substring(a, b) : sample;
            Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, selected);
            startActivity(Intent.createChooser(send, "分享合成文本"));
        });
        root.addView(share);
        Button prepare = new Button(this);
        prepare.setText("准备合成附件");
        prepare.setOnClickListener(v -> prepareAttachment());
        root.addView(prepare);
        setContentView(root);
    }

    private void prepareAttachment() {
        try {
            String existing = getPreferences(MODE_PRIVATE).getString("attachment", null);
            Uri uri = existing == null ? null : Uri.parse(existing);
            if (uri == null) {
                ContentValues values = new ContentValues();
                String name = getPackageName();
                String run = name.substring(name.lastIndexOf(".t") + 1, name.lastIndexOf("."));
                values.put(MediaStore.MediaColumns.DISPLAY_NAME, "Atlas35-" + run + ".txt");
                values.put(MediaStore.MediaColumns.MIME_TYPE, "text/plain");
                values.put(MediaStore.MediaColumns.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS + "/AtlasMindDevice35");
                uri = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
                if (uri == null) throw new IllegalStateException("Downloads insert returned null");
                getPreferences(MODE_PRIVATE).edit().putString("attachment", uri.toString()).apply();
            }
            try (java.io.OutputStream out = getContentResolver().openOutputStream(uri, "wt")) {
                out.write("Synthetic AtlasMind device35 attachment.\n".getBytes(java.nio.charset.StandardCharsets.UTF_8));
            }
            android.widget.Toast.makeText(this, "已准备合成附件", android.widget.Toast.LENGTH_SHORT).show();
        } catch (Exception e) {
            android.widget.Toast.makeText(this, "无法准备附件", android.widget.Toast.LENGTH_SHORT).show();
        }
    }
    @Override protected void onDestroy() { unregisterReceiver(probe); super.onDestroy(); }
}
