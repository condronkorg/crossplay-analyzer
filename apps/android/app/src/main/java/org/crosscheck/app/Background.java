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
import android.view.View;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Analyzes finished games while the app is closed.
 *
 * Check finds the games. A new one, or an analysis that was cut short, starts the page: the app's own one if Android
 * still has it, or else one without a screen. Android decides when that job runs and stops it after about ten minutes.
 * Every analyzed move is saved, so the next job goes on from there.
 */
public final class Background extends JobService {
    private static final int CHECK = 1;
    private static final int CONTINUE = 2;
    private static final long CHECK_EVERY_MS = 30 * 60 * 1000;
    private static final int LOGGED = 8;
    private static final int MOST_FAILURES = 6;  // in a row, until another game finishes

    private static Background running;  // main thread only
    private static AppPage page;
    private static int asks;  // how often the page was asked to look again
    private JobParameters work;

    private static SharedPreferences state(Context context) {
        return context.getSharedPreferences("background", MODE_PRIVATE);
    }

    private static JobInfo.Builder job(Context context, int id) {
        return new JobInfo.Builder(id, new ComponentName(context, Background.class));
    }

    /** Starts or stops the regular checks, to match the person's choice. */
    static void schedule(Context context) {
        JobScheduler jobs = context.getSystemService(JobScheduler.class);
        Check.plan(context);
        if (!Notices.on(context)) {
            jobs.cancelAll();
        } else if (jobs.getPendingJob(CHECK) == null) {
            jobs.schedule(job(context, CHECK).setPeriodic(CHECK_EVERY_MS).setPersisted(true).setRequiresBatteryNotLow(true)
                .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY).build());
        }
    }

    /** The person left the app during an analysis. Without a job, Android would soon freeze it. */
    static void carryOn(Context context) {
        if (!Notices.on(context)) return;
        state(context).edit().putBoolean("unfinished", true).putInt("failures", 0).apply();
        workNow(context);
    }

    /** After a check: `fresh` when the page has something to look at, such as another finished game. */
    static void goOn(Context context, boolean fresh) {
        if (MainActivity.onScreen()) return;
        boolean unfinished = state(context).getBoolean("unfinished", false);
        if (running != null) {
            if (unfinished) note(context, "working");
            if (fresh) askPage();
        } else if (fresh || (unfinished && context.getSystemService(JobScheduler.class).getPendingJob(CONTINUE) == null)) {
            workNow(context);
        }
    }

    private static void askPage() {
        asks++;
        if (!MainActivity.check(asks) && page != null) page.check(asks);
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
        if (checked != 0) status.put("checked", checked).put("note", state(context).getString("note", "")).put("log", log(context));
        return status.put("restricted", Build.VERSION.SDK_INT >= 28 && context.getSystemService(ActivityManager.class).isBackgroundRestricted());
    }

    private static void note(Context context, String note) {
        state(context).edit().putString("note", note).apply();
    }

    /** A check ended. `games` is how many finished games NYT listed, or -1 without a list, and `fresh` how many were news. */
    static void looked(Context context, String note, int games, int fresh) {
        state(context).edit().putLong("checked", System.currentTimeMillis()).putString("note", note).apply();
        keep(context, "check", note, games, fresh);
    }

    private static JSONArray log(Context context) {
        try {
            return new JSONArray(state(context).getString("log", "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    /** Adds to the record of the last checks, newest first. The menu shows it, to see on a phone why a game was missed. */
    static void keep(Context context, String by, String note, int games, int fresh) {
        try {
            JSONArray old = log(context), log = new JSONArray();
            log.put(new JSONObject().put("at", System.currentTimeMillis()).put("by", by).put("note", note).put("games", games).put("fresh", fresh));
            for (int i = 0; i < old.length() && log.length() < LOGGED; i++) log.put(old.get(i));
            state(context).edit().putString("log", log.toString()).apply();
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    /** Whether it is time again to have the page ask for the games. Counts as asked if so. */
    static boolean pageIsDue(Context context, long every) {
        long now = System.currentTimeMillis(), ago = now - state(context).getLong("paged", 0);
        if (ago >= 0 && ago < every) return false;
        state(context).edit().putLong("paged", now).apply();
        return true;
    }

    /** Whether a job is analyzing now. */
    static boolean working() { return running != null; }

    /** The finished games of the last check, or null before the first one. */
    static Set<String> known(Context context) {
        return state(context).getStringSet("games", null);
    }

    /** Keeps the list of finished games. True if one of them is new. */
    static boolean remember(Context context, Set<String> finished) {
        Set<String> known = known(context);
        if (known != null && known.containsAll(finished)) return false;
        state(context).edit().putStringSet("games", finished).putBoolean("unfinished", true).putInt("failures", 0).apply();
        return true;
    }

    /** The app is opening: its own page takes over the work. */
    static void handOver() {
        if (running != null) running.finish();
        else closePage();
    }

    /** The page's report. Games are analyzed on battery too, but only refined while the phone charges. */
    static void checked(AppPage from, Context context, int ask, boolean done, boolean refined, String failed) {
        if (!done || (from != page && !MainActivity.owns(from))) return;
        if (running != null && ask != asks) return;  // it hasn't looked at the newest game yet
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
        if (job.getJobId() == CHECK) {
            Check.run(getApplicationContext(), () -> jobFinished(job, false));
            return true;
        }
        if (!Notices.on(this) || MainActivity.onScreen()) return false;
        running = this;
        work = job;
        if (state(this).getBoolean("unfinished", false)) note(this, "working");
        Notices.updateProgress(getApplicationContext());
        analyze();
        return true;
    }

    private void analyze() {
        asks++;
        if (MainActivity.check(asks)) return;
        asks = 0;  // a new page starts to look by itself
        page = new AppPage(getApplicationContext(), new NoScreen(), "/#background");
        // The page lays itself out for a phone even though nobody sees it.
        float density = getResources().getDisplayMetrics().density;
        int width = Math.round(412 * density), height = Math.round(860 * density);
        page.web.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
        page.web.layout(0, 0, width, height);
    }

    private void finish() {
        closePage();
        if (running == this) running = null;
        Notices.updateProgress(getApplicationContext());
        if (work == null) return;
        // It comes back for what is left, a little later each time.
        jobFinished(work, !MainActivity.onScreen() && state(this).getBoolean("unfinished", false));
        work = null;
    }

    private static void closePage() {
        AppPage leaving = page;
        page = null;
        if (leaving != null) leaving.leave();
    }

    @Override
    public boolean onStopJob(JobParameters job) {
        if (job.getJobId() == CHECK) return false;
        if (state(this).getBoolean("unfinished", false)) note(this, "paused");
        MainActivity.save();
        closePage();
        work = null;
        if (running == this) running = null;
        Notices.updateProgress(getApplicationContext());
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
