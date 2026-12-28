package org.crosscheck.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.IOException;
import java.util.HashSet;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Asks NYT whether another game has finished. That is one request, and Background does the work it leads to.
 *
 * It runs on an alarm. Android allows an app only a few minutes of jobs in some hours, and an analysis uses them up:
 * a check that is a job as well then waits for hours. The regular job in Background is the second way to get here,
 * for when Android drops the alarm, such as after a restart.
 */
public final class Check extends BroadcastReceiver {
    private static final long EVERY_MS = BuildConfig.CHECK_MINUTES * 60 * 1000L;
    private static final long LONGEST_MS = 50 * 1000;  // Android gives a receiver a minute
    private static final String GAMES = "/svc/games/mp/subscribe/fallback";
    private static boolean checking;  // main thread only

    /** Plans the next check, in place of an earlier plan. */
    static void plan(Context context) {
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        if (Notices.on(context)) alarms.setAndAllowWhileIdle(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + EVERY_MS, alarm(context));
        else alarms.cancel(alarm(context));
    }

    private static PendingIntent alarm(Context context) {
        return PendingIntent.getBroadcast(context, 0, new Intent(context, Check.class), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    @Override
    public void onReceive(Context context, Intent intent) {
        PendingResult result = goAsync();
        run(context.getApplicationContext(), result::finish);
    }

    /** One check, and the plan for the next one. `after` runs once, on the main thread. */
    static void run(Context context, Runnable after) {
        plan(context);
        if (!Notices.on(context) || MainActivity.onScreen() || checking) { after.run(); return; }
        checking = true;
        Handler handler = new Handler(Looper.getMainLooper());
        boolean[] ended = new boolean[1];
        Runnable end = () -> {
            if (ended[0]) return;
            ended[0] = true;
            checking = false;
            after.run();
        };
        handler.postDelayed(end, LONGEST_MS);
        new Thread(() -> {
            boolean fresh = newGames(context);
            handler.post(() -> {
                Background.goOn(context, fresh);
                end.run();
            });
        }).start();
    }

    // Without an NYT session here, the website may still have one, and only the page can ask it.
    private static boolean newGames(Context context) {
        if (!Nyt.connected(context)) { Background.looked(context, ""); return true; }
        try {
            Nyt.Response response = Nyt.get(GAMES);
            if (response.status == 401 || response.status == 403) { Background.looked(context, "session"); return true; }
            if (response.status != 200) { Background.looked(context, "nyt"); return false; }
            Set<String> finished = finishedGames(response.body);
            Background.looked(context, "");
            return Background.remember(context, finished);
        } catch (IOException e) {
            Background.looked(context, "offline");
            return false;  // the next check tries again
        } catch (JSONException e) {
            Background.looked(context, "nyt");
            return false;
        }
    }

    private static Set<String> finishedGames(String body) throws JSONException {
        Set<String> found = new HashSet<>();
        JSONArray messages = new JSONObject(body).getJSONArray("msgs");
        for (int i = 0; i < messages.length(); i++) {
            JSONObject message = messages.optJSONObject(i);
            JSONObject recent = message == null ? null : message.optJSONObject("recent-games");
            JSONArray games = recent == null ? null : recent.optJSONArray("games");
            for (int j = 0; games != null && j < games.length(); j++) {
                JSONObject game = games.getJSONObject(j);
                if ("crossplay".equals(game.optString("game")) && "completed".equals(game.optString("game_status"))) found.add(game.getString("id"));
            }
        }
        return found;
    }
}
