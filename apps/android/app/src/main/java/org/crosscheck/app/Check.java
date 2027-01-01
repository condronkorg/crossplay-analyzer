package org.crosscheck.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import java.io.IOException;
import java.util.Collections;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Asks NYT whether another game has finished. That is one request, and Background does the work it leads to.
 *
 * It runs on an alarm. Android allows an app only a few minutes of jobs in some hours, and an analysis uses them up:
 * a check that is a job as well then waits for hours. The regular job in Background is the second way to get here,
 * for when Android drops the alarm. Restarting the phone and updating the app also lead here.
 */
public final class Check extends BroadcastReceiver {
    private static final long EVERY_MS = BuildConfig.CHECK_MINUTES * 60 * 1000L;
    private static final long LONGEST_MS = 50 * 1000;  // Android gives a receiver a minute
    // A phone without a list of its own needs the whole page to get one, so that happens at every second check.
    private static final long PAGE_EVERY_MS = EVERY_MS * 3 / 2;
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
            String[] note = {""};
            Map<String, JSONArray> games = finishedGames(context, note);
            Set<String> finished = games == null ? null : games.keySet();
            Map<String, String> fresh = games == null ? Collections.emptyMap() : opponents(games, Notices.unseen(context, finished));
            handler.post(() -> {
                Background.looked(context, note[0], finished == null ? -1 : finished.size(), fresh.size());
                if (finished != null) Notices.finished(context, fresh, finished, Collections.emptySet());
                // Without an NYT session here, the website may still have one that works, and only the page can use it.
                boolean blind = finished == null && (note[0].isEmpty() || note[0].equals("session"));
                Background.goOn(context, blind ? Background.pageIsDue(context, PAGE_EVERY_MS) : finished != null && Background.remember(context, finished));
                end.run();
            });
        }).start();
    }

    // Null when there is no list, with the reason in `note` unless the phone simply has no NYT session.
    private static Map<String, JSONArray> finishedGames(Context context, String[] note) {
        if (!Nyt.connected(context)) return null;
        try {
            Nyt.Response response = Nyt.get(GAMES);
            if (response.status == 200) {
                Map<String, JSONArray> games = finishedGames(response.body);
                // An empty list can also mean that NYT no longer knows who is asking.
                if (!games.isEmpty() || Nyt.hasPlayer()) return games;
                note[0] = "session";
            } else {
                note[0] = response.status == 401 || response.status == 403 ? "session" : "nyt";
            }
        } catch (IOException e) {
            note[0] = "offline";  // the next check tries again
        } catch (JSONException | RuntimeException e) {
            note[0] = "nyt";  // a crash here would repeat at every check, and nobody would see it
        }
        return null;
    }

    // The players of each finished game.
    private static Map<String, JSONArray> finishedGames(String body) throws JSONException {
        Map<String, JSONArray> found = new HashMap<>();
        JSONArray messages = new JSONObject(body).getJSONArray("msgs");
        for (int i = 0; i < messages.length(); i++) {
            JSONObject message = messages.optJSONObject(i);
            JSONObject recent = message == null ? null : message.optJSONObject("recent-games");
            JSONArray games = recent == null ? null : recent.optJSONArray("games");
            for (int j = 0; games != null && j < games.length(); j++) {
                JSONObject game = games.getJSONObject(j);
                if ("crossplay".equals(game.optString("game")) && "completed".equals(game.optString("game_status"))) found.put(game.getString("id"), game.optJSONArray("players"));
            }
        }
        return found;
    }

    // Who the games in `ids` were against. An empty name when that is not known: the game still finished.
    private static Map<String, String> opponents(Map<String, JSONArray> games, Set<String> ids) {
        Map<String, String> names = new HashMap<>();
        if (ids.isEmpty()) return names;
        String me = null;
        try {
            me = Nyt.player();
        } catch (IOException | RuntimeException e) {
            // without names then
        }
        for (String id : ids) {
            JSONArray players = games.get(id);
            String name = "";
            for (int i = 0; me != null && players != null && i < players.length(); i++) {
                JSONObject player = players.optJSONObject(i);
                if (player != null && !player.optString("id").equals(me) && !player.isNull("username")) name = player.optString("username");
            }
            names.put(id, name);
        }
        return names;
    }
}
