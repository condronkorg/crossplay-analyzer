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
import org.json.JSONException;
import org.json.JSONObject;

/** "Your game is ready" notifications. Turning them off also turns off the checks behind them. */
final class Notices {
    static final String GAME = "game";
    private static final String CHANNEL = "ready";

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

    static void show(Context context, String game, String title, String text) {
        if (!on(context) || MainActivity.onScreen() || !isGame(game)) return;
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL, context.getString(R.string.notices), NotificationManager.IMPORTANCE_DEFAULT));
        Intent open = new Intent(context, MainActivity.class).putExtra(GAME, game).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        manager.notify(game, 1, new Notification.Builder(context, CHANNEL)
            .setSmallIcon(R.drawable.notice)
            .setColor(context.getColor(R.color.green))
            .setContentTitle(title)
            .setContentText(text)
            .setAutoCancel(true)
            .setContentIntent(PendingIntent.getActivity(context, game.hashCode(), open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT))
            .build());
    }

    static void clear(Context context) {
        context.getSystemService(NotificationManager.class).cancelAll();
    }
}
