package org.crosscheck.app;

import android.app.ActivityManager;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import java.io.IOException;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Looks for finished games while the app is closed, and analyzes them.
 *
 * A check is one request to NYT. Only a new finished game, or an analysis that was cut short, starts the page:
 * the app's own one if Android still has it, or else one without a screen. Android decides when a job runs and
 * stops it after about ten minutes. Every analyzed move is saved, so the next job goes on from there.
 */
public final class Background extends JobService {
    private static final int CHECK = 1;
    private static final int CONTINUE = 2;
    private static final long EVERY_MS = 30 * 60 * 1000;
    private static final long SAVE_MS = 1500;
    private static final int MOST_FAILURES = 6;  // in a row, until another game finishes
    private static final String GAMES = "/svc/games/mp/subscribe/fallback";

    private static Background running;  // main thread only
    private static AppPage page;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<JobParameters> jobs = new ArrayList<>();

    private static SharedPreferences state(Context context) {
        return context.getSharedPreferences("background", MODE_PRIVATE);
    }

    private static JobInfo.Builder job(Context context, int id) {
        return new JobInfo.Builder(id, new ComponentName(context, Background.class));
    }

    /** Starts or stops the regular checks, to match the person's choice. */
    static void schedule(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (!Notices.on(context)) {
            jobs.cancelAll();
        } else if (jobs.getPendingJob(CHECK) == null) {
            jobs.schedule(job(context, CHECK).setPeriodic(EVERY_MS).setPersisted(true).setRequiresBatteryNotLow(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
        }
    }

    /** The person left the app during an analysis. Without a job, Android would soon freeze it. */
    static void carryOn(Context context) {
        if (!Notices.on(context)) return;
        state(context).edit().putBoolean("unfinished", true).putInt("failures", 0).apply();
        workNow(context);
    }

    // Android gives an expedited job more of the processor and a time allowance of its own, until that runs out.
    private static void workNow(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        if (Build.VERSION.SDK_INT >= 31 && jobs.schedule(job(context, CONTINUE).setExpedited(true).build()) == JobScheduler.RESULT_SUCCESS) return;
        jobs.schedule(job(context, CONTINUE).setMinimumLatency(1).build());
    }

    /** Adds what the menu shows about the checks. */
    static JSONObject describe(Context context, JSONObject status) throws JSONException {
        long checked = state(context).getLong("checked", 0);
        if (checked != 0) status.put("checked", checked).put("note", state(context).getString("note", ""));
        return status.put("restricted", Build.VERSION.SDK_INT >= 28 && context.getSystemService(ActivityManager.class).isBackgroundRestricted());
    }

    private static void note(Context context, String note) {
        state(context).edit().putString("note", note).apply();
    }

    /** The app is opening: its own page takes over the work. */
    static void handOver() {
        if (running != null) running.finish();
        else closePage();
    }

    /** The page's report. Games are analyzed on battery too, but only refined while the phone charges. */
    static void checked(Context context, boolean done, boolean refined, String failed) {
        if (!done) return;
        int failures = failed == null ? 0 : state(context).getInt("failures", 0) + 1;
        if (failed != null && running == null) return;  // on screen, the person sees what is wrong
        // An ended session stays the reason, and trying again soon would not help.
        boolean session = failed != null && "session".equals(state(context).getString("note", ""));
        state(context).edit().putInt("failures", failures).putString("note", failed == null ? "" : session ? "session" : failed)
            .putBoolean("unfinished", failed != null && !session && failures < MOST_FAILURES).apply();
        if (running != null && (refined || !AppPage.charging(context))) running.finish();
    }

    @Override
    public boolean onStartJob(JobParameters job) {
        if (!Notices.on(this) || MainActivity.onScreen()) return false;
        running = this;
        jobs.add(job);
        if (jobs.size() > 1) return true;  // the work under way covers this one
        new Thread(() -> {
            state(this).edit().putLong("checked", System.currentTimeMillis()).putString("note", "").apply();
            boolean fresh = newGames(), needed = fresh || state(this).getBoolean("unfinished", false);
            handler.post(() -> {
                if (!jobs.isEmpty()) {
                    if (needed) analyze();
                    else finish();
                }
            });
        }).start();
        return true;
    }

    // Without an NYT session here, the website may still have one, and only the page can ask it.
    private boolean newGames() {
        if (!Nyt.connected(this)) return true;
        try {
            Nyt.Response response = Nyt.get(GAMES);
            // The website may still have a session that works, and only the page can use it.
            if (response.status == 401 || response.status == 403) { note(this, "session"); return true; }
            if (response.status != 200) { note(this, "nyt"); return false; }
            Set<String> finished = finishedGames(response.body);
            Set<String> known = state(this).getStringSet("games", null);
            if (known != null && known.containsAll(finished)) return false;
            state(this).edit().putStringSet("games", finished).putBoolean("unfinished", true).putInt("failures", 0).apply();
            return true;
        } catch (IOException e) {
            note(this, "offline");
            return false;  // the next check tries again
        } catch (JSONException e) {
            note(this, "nyt");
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

    private void analyze() {
        if (MainActivity.onScreen()) { finish(); return; }
        if (state(this).getBoolean("unfinished", false)) {
            note(this, "working");
            if (jobs.stream().noneMatch(job -> job.getJobId() == CONTINUE)) workNow(this);
        }
        if (MainActivity.check() || page != null) return;
        page = new AppPage(getApplicationContext(), new NoScreen(), "/#background");
        // The page lays itself out for a phone even though nobody sees it.
        float density = getResources().getDisplayMetrics().density;
        int width = Math.round(412 * density), height = Math.round(860 * density);
        page.web.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
        page.web.layout(0, 0, width, height);
    }

    private void finish() {
        closePage();
        // Only one of them comes back for what is left, a little later each time.
        boolean again = !MainActivity.onScreen() && state(this).getBoolean("unfinished", false);
        for (JobParameters job : jobs) {
            jobFinished(job, again && (job.getJobId() == CONTINUE || jobs.size() == 1));
        }
        jobs.clear();
        if (running == this) running = null;
    }

    private static void closePage() {
        AppPage closing = page;
        page = null;
        if (closing == null) return;
        closing.script("window.CrosscheckBridge && CrosscheckBridge.save()");
        new Handler(Looper.getMainLooper()).postDelayed(closing::close, SAVE_MS);
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        jobs.removeIf(each -> each.getJobId() == job.getJobId());
        if (jobs.isEmpty()) {
            if (state(this).getBoolean("unfinished", false)) note(this, "paused");
            MainActivity.save();
            closePage();
            if (running == this) running = null;
        }
        return state(this).getBoolean("unfinished", false);  // go on when Android allows more work
    }

    private static final class NoScreen implements AppPage.Owner {
        @Override
        public boolean run(int id, String name, JSONObject args) {
            if (page == null) return true;
            switch (name) {
                case "nyt.signIn" -> page.settle(id, true, notConnected());  // nobody is there to sign in
                case "app.notices" -> page.settle(id, true, Notices.status(page.web.getContext()));
                case "app.keepAwake", "app.background" -> page.settle(id, true, null);
                default -> { return false; }
            }
            return true;
        }

        @Override
        public void gone() {
            if (page != null) page.close();
            page = null;
            if (running != null) running.finish();
        }

        @Override
        public void openInBrowser(Uri url) {}
    }

    static JSONObject notConnected() {
        try {
            return new JSONObject().put("connected", false);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
