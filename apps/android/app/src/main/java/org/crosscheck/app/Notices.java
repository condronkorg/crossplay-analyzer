package org.crosscheck.app;

import android.Manifest;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.service.notification.StatusBarNotification;
import java.util.Collection;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * One notification for each finished game: "Game finished" while it is analyzed, and "Analysis ready" in its place
 * afterwards. Both make a sound. Turning them off also turns off the checks behind them.
 */
final class Notices {
    static final String GAME = "game";
    private static final String READY = "ready", FINISHED = "finished_games";  // channels
    private static final String SILENT = "finished";  // builds 34 and 35. Android never lets an app make a channel louder.
    private static final String TEST = "test";
    private static final String TITLE = "crosscheck.title";

    private Notices() {}

    private static SharedPreferences state(Context context) {
        return context.getSharedPreferences("notices", Context.MODE_PRIVATE);
    }

    static boolean allowed(Context context) {
        return (Build.VERSION.SDK_INT < 33 || context.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED)
            && context.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    static boolean on(Context context) {
        return state(context).getBoolean("on", true) && allowed(context);
    }

    static void setOn(Context context, boolean on) {
        state(context).edit().putBoolean("on", on).apply();
    }

    static boolean asked(Context context) {
        return state(context).getBoolean("asked", false);
    }

    static void setAsked(Context context) {
        state(context).edit().putBoolean("asked", true).apply();
    }

    static JSONObject status(Context context) {
        try {
            return Background.describe(context, new JSONObject().put("on", on(context)));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    static boolean isGame(String id) {
        return id != null && id.matches("[a-z0-9]{6,32}");
    }

    /** The analysis of a game is ready. While the app is open, only a game that turned up since then is news. */
    static void ready(Context context, String game, String title, String text) {
        boolean waited = waits(context, game, false);
        if (on(context) && (waited || !MainActivity.onScreen()) && isGame(game)) show(context, READY, game, title, text);
    }

    /** The person opened the game in the app. */
    static void opened(Context context, String game) {
        waits(context, game, false);
        context.getSystemService(NotificationManager.class).cancel(game, 1);
    }

    /** Which of these finished games neither a check nor the page has reported yet. None before the first report. */
    static Set<String> unseen(Context context, Set<String> games) {
        Set<String> seen = seen(context), left = new HashSet<>(games);
        if (seen == null) left.clear();
        else left.removeAll(seen);
        return left;
    }

    // Build 33 and older kept only the list of the last check.
    private static Set<String> seen(Context context) {
        Set<String> seen = state(context).getStringSet("seen", null);
        return seen == null ? Background.known(context) : seen;
    }

    /**
     * Announces the `fresh` games (with their opponents) that were not reported before. `all` is every finished game.
     * The `analyzed` ones go straight to "Analysis ready", which the page sends next.
     */
    static void finished(Context context, Map<String, String> fresh, Collection<String> all, Set<String> analyzed) {
        Set<String> seen = seen(context), now = new HashSet<>(all);
        if (seen != null) now.addAll(seen);
        now.addAll(fresh.keySet());
        if (!now.equals(state(context).getStringSet("seen", null))) state(context).edit().putStringSet("seen", now).apply();
        if (!on(context)) return;
        int told = 0;
        for (Map.Entry<String, String> game : fresh.entrySet()) {
            if (!isGame(game.getKey()) || (seen != null && seen.contains(game.getKey()))) continue;
            String title = context.getString(R.string.finished);
            waits(context, game.getKey(), true);
            if (analyzed.contains(game.getKey())) continue;
            show(context, FINISHED, game.getKey(), game.getValue().isEmpty() ? title : title + ": " + game.getValue(), progress(context));
            told++;
        }
        if (told > 0) Background.keep(context, "sent", "", -1, told);
    }

    /** What a finished game looks and sounds like on this phone, whenever the person wants to see it. */
    static void test(Context context) {
        if (on(context)) show(context, FINISHED, TEST, context.getString(R.string.finished), context.getString(R.string.test));
    }

    // The games whose "Game finished" has not been replaced yet. Android's own list lags behind a notification just sent.
    private static Set<String> waiting(Context context) {
        return state(context).getStringSet("waiting", Set.of());
    }

    // Returns whether that changed anything.
    private static boolean waits(Context context, String game, boolean waits) {
        Set<String> games = new HashSet<>(waiting(context));
        boolean changed = waits ? games.add(game) : games.remove(game);
        if (changed) state(context).edit().putStringSet("waiting", games).apply();
        return changed;
    }

    private static String progress(Context context) {
        return context.getString(Background.working() || MainActivity.onScreen() ? R.string.analyzing : R.string.waiting);
    }

    /** The analysis started or stopped: "Game finished" notifications that are still there say so. */
    static void updateProgress(Context context) {
        writeProgress(context);
        // A job can start right after the check sends the notification, before Android lists it.
        new Handler(Looper.getMainLooper()).postDelayed(() -> writeProgress(context), 2000);
    }

    private static void writeProgress(Context context) {
        for (StatusBarNotification shown : context.getSystemService(NotificationManager.class).getActiveNotifications()) {
            String title = shown.getNotification().extras.getString(TITLE);
            if (title != null && waiting(context).contains(shown.getTag())) show(context, FINISHED, shown.getTag(), title, progress(context));
        }
    }

    private static void show(Context context, String channel, String game, String title, String text) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        boolean ready = channel.equals(READY);
        manager.deleteNotificationChannel(SILENT);
        manager.createNotificationChannel(new NotificationChannel(channel, context.getString(ready ? R.string.notices : R.string.finished_notices),
            NotificationManager.IMPORTANCE_DEFAULT));
        Intent open = new Intent(context, MainActivity.class).putExtra(GAME, game).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Bundle extras = new Bundle();
        extras.putString(TITLE, title);
        manager.notify(game, 1, new Notification.Builder(context, channel)
            .setSmallIcon(R.drawable.notice)
            .setColor(context.getColor(R.color.green))
            .setContentTitle(title)
            .setContentText(text)
            .setAutoCancel(true)
            .setOnlyAlertOnce(!ready)  // "Analyzing now" makes no second sound
            .addExtras(extras)
            .setContentIntent(PendingIntent.getActivity(context, game.hashCode(), open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
            .build());
    }

    static void clear(Context context) {
        state(context).edit().remove("waiting").apply();
        context.getSystemService(NotificationManager.class).cancelAll();
    }
}
