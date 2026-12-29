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
import java.util.HashSet;
import java.util.Set;

public final class PracticeReminder extends BroadcastReceiver {
    static final String SETTINGS = "dev.atlasmind.reference.SET_REMINDERS";
    static final String OPEN = "dev.atlasmind.reference.OPEN_REMINDER";
    private static final String ALARM = "dev.atlasmind.reference.PRACTICE_ALARM";
    private static final String CHANNEL = "practice";
    private static final String ENABLED = "enabled";
    private static final String PLAN = "plan";
    private static final String TAP = "tap/";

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

    static boolean allowed(Context context) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        NotificationChannel channel = manager.getNotificationChannel(CHANNEL);
        return enabled(context) && manager.areNotificationsEnabled() && channel != null
            && channel.getImportance() != NotificationManager.IMPORTANCE_NONE;
    }

    // Consume on receipt, before waiting for the WebView or making a network request.
    static ReminderTap takeTap(Context context, Intent intent) {
        ReminderTap tap = ReminderTap.parse(intent.getDataString(), System.currentTimeMillis());
        if (tap == null) return null;
        SharedPreferences state = prefs(context);
        String slot = TAP + tap.account + "/" + tap.coach;
        if (!tap.uri.equals(state.getString(slot, ""))) return null;
        state.edit().remove(slot).apply();
        if (!allowed(context) || !tap.account.equals(parse(state.getString(PLAN, "{}")).optString("account")))
            return null;
        return tap;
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
            SharedPreferences state = prefs(ctx);
            SharedPreferences.Editor edit = state.edit();
            for (String name : state.getAll().keySet()) if (name.startsWith(TAP)) edit.remove(name);
            edit.apply();
            manager.cancelAll();
            return;
        }
        Set<String> nextDue = new HashSet<>();
        addDates(current, "items", nextDue);
        addDates(current, "late", nextDue);
        reconcileEntries(ctx, manager, previous, "items", nextDue);
        reconcileEntries(ctx, manager, previous, "late", nextDue);
    }

    private static void reconcileEntries(Context ctx, NotificationManager manager, JSONObject plan,
                                         String field, Set<String> nextDue) {
        JSONArray oldItems = plan.optJSONArray(field);
        if (oldItems == null) return;
        for (int i = 0; i < Math.min(oldItems.length(), 100); i++) {
            JSONObject entry = oldItems.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key == null) continue;
            String uri = ReminderTap.uri(key, entry.optLong("due", -1));
            if (!nextDue.contains(uri)) {
                String tag = notificationTag(plan, entry);
                SharedPreferences state = prefs(ctx);
                // Tomorrow's item may share today's coach and version but not its due time.
                if (uri.equals(state.getString(TAP + tag, ""))) {
                    manager.cancel(tag, 1);
                    state.edit().remove(TAP + tag).apply();
                }
            } else if (field.equals("items")) {
                // A fresh plan can arrive before Android delivers the inexact alarm.
                notifyDue(ctx, plan, entry, key);
            }
        }
    }

    private static void addDates(JSONObject plan, String field, Set<String> dates) {
        JSONArray items = plan.optJSONArray(field);
        if (items == null) return;
        for (int i = 0; i < Math.min(items.length(), 100); i++) {
            JSONObject entry = items.optJSONObject(i);
            if (entry == null) continue;
            String key = key(plan, entry);
            if (key != null) dates.add(ReminderTap.uri(key, entry.optLong("due", -1)));
        }
    }

    private static String notificationTag(JSONObject plan, JSONObject entry) {
        return plan.optString("account") + "/" + entry.optString("coach");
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
        if (!ReminderTap.today(due, now)) return;
        String tag = notificationTag(plan, entry);
        SharedPreferences preferences = prefs(context);
        String today = ReminderTap.localDay(now);
        if (today.equals(preferences.getString(tag, ""))) return;
        createChannel(context);
        if (!allowed(context)) return;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        Intent open = context.getPackageManager().getLaunchIntentForPackage(context.getPackageName());
        if (open == null) return;
        String uri = ReminderTap.uri(key, due);
        open.setAction(OPEN).setData(Uri.parse(uri));
        PendingIntent click = PendingIntent.getActivity(context, 0, open,
            PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_ONE_SHOT);
        Notification reminder = new Notification.Builder(context, CHANNEL)
            .setSmallIcon(android.R.drawable.ic_dialog_info).setContentTitle("练习提醒")
            .setContentText("打开 AtlasMind 查看今天的练习。").setVisibility(Notification.VISIBILITY_PRIVATE)
            .setContentIntent(click).setAutoCancel(true).build();
        try { manager.notify(tag, 1, reminder); }
        catch (SecurityException revoked) { return; }
        preferences.edit().putString(tag, today).putString(TAP + tag, uri).apply();
    }
}

// Keep the click independent of both the cached plan and periodic refresh callbacks.
final class ReminderTap {
    private static final String PREFIX = "atlasmind://practice/";
    final String uri, account, coach, version;
    final long due;

    private ReminderTap(String uri, String[] parts) {
        this.uri = uri;
        account = parts[0];
        coach = parts[1];
        version = parts[2];
        due = Long.parseLong(parts[3]);
    }

    static String uri(String key, long due) { return PREFIX + key + "/" + due; }

    static ReminderTap parse(String uri, long now) {
        if (uri == null || !uri.startsWith(PREFIX) || uri.length() > PREFIX.length() + 64 + 32 + 64 + 15 + 3) return null;
        String key = uri.substring(PREFIX.length());
        if (!key.matches("[a-f0-9]{64}/[a-f0-9]{32}/[a-zA-Z0-9_-]{1,64}/[1-9][0-9]{0,14}")) return null;
        ReminderTap tap = new ReminderTap(uri, key.split("/"));
        return today(tap.due, now) ? tap : null;
    }

    static String localDay(long millis) {
        return Instant.ofEpochMilli(millis).atOffset(ZoneOffset.ofHours(8)).toLocalDate().toString();
    }

    static boolean today(long due, long now) {
        return due > 0 && due <= now && localDay(due).equals(localDay(now));
    }

    // All interpolated fields are restricted to the ASCII grammar in parse().
    String script(int generation) {
        return "(async () => {" +
            "const owner=token, coach='" + coach + "';" +
            "const current=()=>owner && owner===token && owner===localStorage.atlasToken;" +
            // A cold start can finish loading the document before home() has fetched the account.
            "for(let i=0; i<100 && current() && !account; i++) await new Promise(r=>setTimeout(r,100));" +
            "const member=()=>current() && account?.coaches?.some(c=>c.id===coach);" +
            "if(!member()) return; const initialView=view;" +
            "const plan=await api('device-reminders');" +
            "if(!member() || view!==initialView || plan?.account!=='" + account + "' || !Array.isArray(plan.late)) return;" +
            "if(plan.late.some(e=>e?.coach===coach && e.version==='" + version + "' && e.due===" + due + ")" +
            " && AtlasDevice.practiceAllowed(" + generation + "," + due + ")) await enter(coach);" +
            "})().catch(()=>{});";
    }
}
