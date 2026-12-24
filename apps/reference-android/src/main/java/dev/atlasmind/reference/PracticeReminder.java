package dev.atlasmind.reference;

import android.app.AlarmManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.HashMap;
import java.util.Map;

public final class PracticeReminder extends BroadcastReceiver {
    static final String SETTINGS = "dev.atlasmind.reference.SET_REMINDERS";
    static final String OPEN = "dev.atlasmind.reference.OPEN_REMINDER";
    private static final String ALARM = "dev.atlasmind.reference.PRACTICE_ALARM";
    private static final String CHANNEL = "practice";
    private static final String ENABLED = "enabled";
    private static final String PLAN = "plan";

    private static SharedPreferences prefs(Context context) {
        return context.getSharedPreferences("practice_reminders", Context.MODE_PRIVATE);
    }

    static boolean enabled(Context context) {
        return prefs(context).getBoolean(ENABLED, false);
    }

    static void enable(Context context, boolean enabled) {
        prefs(context).edit().putBoolean(ENABLED, enabled).apply();
        if (!enabled) {
            replace(context, "{}", false);
            context.getSystemService(NotificationManager.class).cancelAll();
        }
    }

    static void createChannel(Context context) {
        NotificationChannel channel = new NotificationChannel(
            CHANNEL, "练习提醒", NotificationManager.IMPORTANCE_DEFAULT);
        channel.setLockscreenVisibility(Notification.VISIBILITY_PRIVATE);
        context.getSystemService(NotificationManager.class).createNotificationChannel(channel);
    }

    private static JSONObject parse(String raw) {
        try { return new JSONObject(raw); } catch (JSONException ex) { return new JSONObject(); }
    }

    private static String key(JSONObject plan, JSONObject session) {
        String account = plan.optString("account");
        String coach = session.optString("coach");
        String version = session.optString("version");
        if (!account.matches("[a-f0-9]{64}") || !coach.matches("[a-f0-9]{32}") ||
            !version.matches("[a-zA-Z0-9_-]{1,64}")) return null;
        return account + "/" + coach + "/" + version;
    }

    private static PendingIntent alarm(Context ctx, String key) {
        Intent intent = new Intent(ctx, PracticeReminder.class)
            .setAction(ALARM).setData(Uri.parse("atlasmind://reminders/" + key));
        return PendingIntent.getBroadcast(ctx, 0, intent, PendingIntent.FLAG_IMMUTABLE);
    }

    private static void update(Context ctx, JSONObject plan, boolean cancel) {
        JSONArray items = plan.optJSONArray("items");
        if (items == null) return;
        AlarmManager manager = ctx.getSystemService(AlarmManager.class);
        for (int i = 0; i < Math.min(items.length(), 100); i++) {
            JSONObject entry = items.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key == null) continue;
            PendingIntent alarm = alarm(ctx, key);
            long due = entry.optLong("due", -1);
            if (cancel) manager.cancel(alarm);
            else if (due > System.currentTimeMillis()) {
                manager.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, due, alarm);
            }
        }
    }

    static void replace(Context context, String raw, boolean restore) {
        if (raw.length() > 30000) return;
        SharedPreferences state = prefs(context);
        String prior = state.getString(PLAN, "{}");
        String next = enabled(context) ? parse(raw).toString() : "{}";
        if (prior.equals(next)) {
            if (restore && enabled(context)) update(context, parse(next), false);
            return;
        }
        JSONObject previousPlan = parse(prior);
        JSONObject currentPlan = parse(next);
        update(context, previousPlan, true);
        state.edit().putString(PLAN, next).apply();
        reconcileNotifications(context, previousPlan, currentPlan);
        if (enabled(context)) update(context, currentPlan, false);
    }

    private static void reconcileNotifications(Context ctx, JSONObject previous, JSONObject current) {
        NotificationManager manager = ctx.getSystemService(NotificationManager.class);
        if (!previous.optString("account").equals(current.optString("account"))) {
            manager.cancelAll();
            return;
        }
        Map<String, Long> nextDue = new HashMap<>();
        addDates(current, "items", nextDue);
        addDates(current, "late", nextDue);
        reconcileEntries(ctx, manager, previous, "items", nextDue);
        reconcileEntries(ctx, manager, previous, "late", nextDue);
    }

    private static void reconcileEntries(Context ctx, NotificationManager manager, JSONObject plan,
                                         String field, Map<String, Long> nextDue) {
        JSONArray oldItems = plan.optJSONArray(field);
        if (oldItems == null) return;
        for (int i = 0; i < Math.min(oldItems.length(), 100); i++) {
            JSONObject entry = oldItems.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key == null) continue;
            Long next = nextDue.get(key);
            if (next == null) {
                manager.cancel(notificationTag(plan, entry), 1);
            } else if (field.equals("items") && next >= entry.optLong("due", -1)) {
                // A fresh plan can arrive before Android delivers the inexact alarm.
                notifyDue(ctx, plan, entry, key);
            }
        }
    }

    private static void addDates(JSONObject plan, String field, Map<String, Long> dates) {
        JSONArray items = plan.optJSONArray(field);
        if (items == null) return;
        for (int i = 0; i < Math.min(items.length(), 100); i++) {
            JSONObject entry = items.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key != null) dates.put(key, entry.optLong("due", -1));
        }
    }

    private static String notificationTag(JSONObject plan, JSONObject entry) {
        return plan.optString("account") + "/" + entry.optString("coach");
    }

    private static String localDay(long millis) {
        return Instant.ofEpochMilli(millis).atOffset(ZoneOffset.ofHours(8)).toLocalDate().toString();
    }

    @Override public void onReceive(Context context, Intent intent) {
        if (!enabled(context)) return;
        JSONObject plan = parse(prefs(context).getString(PLAN, "{}"));
        if (Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction()) ||
            Intent.ACTION_MY_PACKAGE_REPLACED.equals(intent.getAction())) {
            update(context, plan, false);
            return;
        }
        if (!ALARM.equals(intent.getAction()) || intent.getData() == null) return;
        String target = intent.getData().getPath();
        JSONArray sessions = plan.optJSONArray("items");
        if (sessions == null) return;
        for (int i = 0; i < Math.min(sessions.length(), 100); i++) {
            JSONObject entry = sessions.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key != null && ("/" + key).equals(target)) {
                notifyDue(context, plan, entry, key);
                return;
            }
        }
    }

    private static void notifyDue(Context context, JSONObject plan, JSONObject entry, String key) {
        long due = entry.optLong("due", -1);
        long now = System.currentTimeMillis();
        if (due <= 0 || due > now || !localDay(due).equals(localDay(now))) return;
        String tag = notificationTag(plan, entry);
        SharedPreferences preferences = prefs(context);
        String today = localDay(now);
        if (today.equals(preferences.getString(tag, ""))) return;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        if (!manager.areNotificationsEnabled()) return;
        createChannel(context);
        if (manager.getNotificationChannel(CHANNEL).getImportance() == NotificationManager.IMPORTANCE_NONE) return;
        Intent open = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (open == null) return;
        open.setAction(OPEN)
            .setData(Uri.parse("atlasmind://practice/" + key))
            .putExtra("account", plan.optString("account")).putExtra("coach", entry.optString("coach"));
        PendingIntent click = PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_IMMUTABLE);
        Notification reminder = new Notification.Builder(context, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle("练习提醒")
            .setContentText("打开 AtlasMind 查看今天的练习。").setVisibility(Notification.VISIBILITY_PRIVATE)
            .setContentIntent(click).setAutoCancel(true).build();
        preferences.edit().putString(tag, today).apply();
        manager.notify(tag, 1, reminder);
    }
}
