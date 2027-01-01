package org.crosscheck.app;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.drawable.ColorDrawable;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebView;
import android.widget.FrameLayout;
import android.window.SplashScreenView;
import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Shows the bundled web files and answers the calls that apps/shared/app.js makes. */
public final class MainActivity extends Activity implements AppPage.Owner {
    private static final int NYT_SIGN_IN = 1;
    private static final int CHOOSE_FILE = 2;
    private static final int NOTICES = 3;
    private static final int LONGEST_LAUNCH_MS = 6000;
    private static final int NO_LAUNCH_SCREEN_MS = 600;
    private static final int LONGEST_COVER_MS = 3000;
    private static final int COVER_MS = 200;
    private static MainActivity current;  // main thread only

    private final Handler handler = new Handler(Looper.getMainLooper());
    private FrameLayout root;
    private AppPage page;
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private Integer nytCall;
    private Integer authCall;
    private Integer noticesCall;
    private boolean onScreen;
    private boolean analyzing;
    private View launchScreen;
    private boolean pageShown;
    private boolean launching;
    private View cover;
    private boolean seen;  // since it was last in the background
    private final Runnable uncover = this::uncover;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        setContentView(root);
        Screen.fitInsideSystemBars(this, root, getColor(R.color.paper));
        if (Build.VERSION.SDK_INT >= 31) {
            launching = true;
            getSplashScreen().setOnExitAnimationListener(screen -> {
                launchScreen = screen;
                clearLaunchScreen();
            });
            handler.postDelayed(this::pageIsShown, LONGEST_LAUNCH_MS);
        }
        Background.handOver();
        current = this;
        String game = state == null ? tappedGame(getIntent()) : null;
        showWeb(game == null ? "/" : "/?review=" + game);
    }

    /** Whether the person can see the app. */
    static boolean onScreen() { return current != null && current.onScreen; }

    /** Has the app's page look for finished games while the app is in the background. False if there is no page. */
    static boolean check(int ask) {
        if (current == null) return false;
        current.page.check(ask);
        return true;
    }

    static boolean owns(AppPage page) { return current != null && current.page == page; }

    static void save() {
        if (current != null) current.page.script("window.CrosscheckBridge && CrosscheckBridge.save()");
    }

    // The game of a tapped notification. Opening the app again from the recent apps repeats the old intent.
    private static String tappedGame(Intent intent) {
        String game = intent.getStringExtra(Notices.GAME);
        return Notices.isGame(game) && (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) == 0 ? game : null;
    }

    @Override
    protected void onStart() {
        super.onStart();
        onScreen = true;
        Notices.clear(this);
        Background.schedule(this);
    }

    @Override
    protected void onStop() {
        super.onStop();
        onScreen = false;
        seen = false;
        if (analyzing) Background.carryOn(this);
        Notices.updateProgress(getApplicationContext());
    }

    // Android's launch screen stays until the page has drawn its own tile in the same place. Then it fades, and
    // the page moves its tile up to where it belongs.
    private void clearLaunchScreen() {
        if (Build.VERSION.SDK_INT < 31 || !pageShown || launchScreen == null) return;
        SplashScreenView screen = (SplashScreenView) launchScreen;
        launchScreen = null;
        screen.animate().alpha(0).setDuration(120).withEndAction(() -> {
            screen.remove();
            launchIsOver();
        });
    }

    private void pageIsShown() {
        pageShown = true;
        clearLaunchScreen();
        // Android doesn't show a launch screen every time.
        handler.postDelayed(this::launchIsOver, NO_LAUNCH_SCREEN_MS);
    }

    private void launchIsOver() {
        if (!launching || launchScreen != null) return;
        launching = false;
        web.evaluateJavascript("window.entryLaunchOver = true; window.entryLaunchDone && entryLaunchDone()", null);
    }

    // The launch screen centers its tile on the whole screen, the page on the part between the system bars.
    // The page gets the difference with its address, because a slow page can still be loading when the launch
    // screen goes. lineUpLoadingScreen then measures the real one.
    private String launchHash() {
        if (Build.VERSION.SDK_INT < 31) return "#launch";
        Insets space = getWindowManager().getCurrentWindowMetrics().getWindowInsets()
            .getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
        return String.format(Locale.ROOT, "#launch=%.2f",
            (space.bottom - space.top) / 2f / getResources().getDisplayMetrics().density);
    }

    private void lineUpLoadingScreen(WebView view) {
        int[] place = new int[2];
        view.getLocationInWindow(place);
        float shift = getWindow().getDecorView().getHeight() / 2f - (place[1] + view.getHeight() / 2f);
        float pixels = shift / getResources().getDisplayMetrics().density;
        view.evaluateJavascript(String.format(Locale.ROOT,
            "document.documentElement.style.setProperty('--entry-shift', '%.2fpx')", pixels),
            done -> page.afterDrawing(this::pageIsShown));
    }

    private void showWeb(String address) {
        page = new AppPage(this, this, address + (launching ? launchHash() : ""));
        web = page.web;
        web.setWebChromeClient(new Files());
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
    }

    // A tapped notification brings the app back with whatever was open. An empty screen in the page's color hides
    // that until the page shows its loading screen, and then fades. If the app is being looked at, it fades in too.
    private void coverPage(boolean atOnce) {
        handler.removeCallbacks(uncover);
        if (cover != null) root.removeView(cover);
        cover = new View(this);
        cover.setBackgroundColor(((ColorDrawable) root.getBackground()).getColor());
        root.addView(cover, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        if (!atOnce) {
            cover.setAlpha(0);
            cover.animate().alpha(1).setDuration(COVER_MS);
        }
        handler.postDelayed(uncover, LONGEST_COVER_MS);
    }

    private void uncover() {
        handler.removeCallbacks(uncover);
        View old = cover;
        cover = null;
        if (old != null) old.animate().alpha(0).setDuration(COVER_MS).withEndAction(() -> root.removeView(old));
    }

    @Override
    public void shown(WebView view) {
        if (launching) lineUpLoadingScreen(view);
        else if (cover != null) page.afterDrawing(this::uncover);
    }

    // Start the page again instead of closing the app.
    @Override
    public void gone() {
        root.removeView(web);
        page.close();
        showWeb("/");
    }

    private final class Files extends WebChromeClient {
        @Override
        public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
            if (fileCallback != null) fileCallback.onReceiveValue(null);
            fileCallback = callback;
            try {
                startActivityForResult(params.createIntent(), CHOOSE_FILE);
            } catch (ActivityNotFoundException e) {
                fileCallback = null;
                return false;
            }
            return true;
        }
    }

    @Override
    public boolean run(int id, String name, JSONObject args) {
        switch (name) {
            case "nyt.signIn" -> {
                // An ended session shows NYT's page only to someone who is looking.
                if (!onScreen) { settle(id, true, Background.notConnected()); return true; }
                if (nytCall != null) settle(nytCall, true, page.connected());
                nytCall = id;
                startActivityForResult(new Intent(this, NytSignInActivity.class)
                    .putExtra(NytSignInActivity.URL, args.optString("url")), NYT_SIGN_IN);
            }
            case "auth.open" -> {
                if (authCall != null) fail(authCall, "cancelled", "Google sign-in was closed before it finished.");
                authCall = id;
                openInBrowser(Uri.parse(args.optString("url")));
            }
            case "app.copy" -> {
                getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Crosscheck", args.optString("text")));
                settle(id, true, null);
            }
            case "app.background" -> {
                Matcher parts = Pattern.compile("rgb\\((\\d+), (\\d+), (\\d+)\\)").matcher(args.optString("color"));
                if (parts.matches()) {
                    Screen.setBarColor(this, root, Color.rgb(Integer.parseInt(parts.group(1)),
                        Integer.parseInt(parts.group(2)), Integer.parseInt(parts.group(3))));
                }
                settle(id, true, null);
            }
            case "app.keepAwake" -> {
                analyzing = args.optBoolean("on");
                if (analyzing && AppPage.charging(this)) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                settle(id, true, null);
            }
            case "app.notices" -> notices(id, args);
            default -> { return false; }
        }
        return true;
    }

    // Asks for Android's permission once by itself, and again whenever the person turns notifications on.
    private void notices(int id, JSONObject args) {
        boolean turnOn = args.optBoolean("on"), ask = args.optBoolean("ask") && !Notices.asked(this);
        if (args.has("on")) Notices.setOn(this, turnOn);
        if (args.optBoolean("test")) Notices.test(this);
        if ((turnOn || ask) && !Notices.allowed(this) && noticesCall == null) {
            boolean canAsk = Build.VERSION.SDK_INT >= 33 &&
                (!Notices.asked(this) || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS));
            Notices.setAsked(this);
            if (canAsk) {
                noticesCall = id;
                requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, NOTICES);
                return;
            }
            // Android no longer shows its question after a second no. Its settings can still allow them.
            if (turnOn) {
                noticesCall = id;
                startActivityForResult(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()), NOTICES);
                return;
            }
        }
        noticesChanged(id);
    }

    private void noticesChanged(Integer id) {
        Background.schedule(this);
        if (id != null) settle(id, true, Notices.status(this));
    }

    @Override
    public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        if (request != NOTICES) return;
        noticesChanged(noticesCall);
        noticesCall = null;
    }

    private void settle(int id, boolean ok, JSONObject value) { page.settle(id, ok, value); }

    private void fail(int id, String code, String message) { page.fail(id, code, message); }

    @Override
    public void openInBrowser(Uri url) {
        // The extra shows the page as a tab over the app where the browser supports it.
        Bundle tab = new Bundle();
        tab.putBinder("android.support.customtabs.extra.SESSION", null);
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, url).putExtras(tab));
        } catch (ActivityNotFoundException e) { /* no browser: stay on this page */ }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        String game = tappedGame(intent);
        if (game != null) openTapped(game);
        Uri url = intent.getData();
        if (authCall == null || url == null || !"crosscheck".equals(url.getScheme())) return;
        try {
            settle(authCall, true, new JSONObject().put("url", url.toString()));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        authCall = null;
    }

    private void openTapped(String game) {
        if (launching) { page.open(game, "#launch", () -> {}); return; }
        // Android pauses the app for a moment to hand over the tap, also when it is on the screen.
        boolean away = !seen;
        coverPage(away);
        AppPage asked = page;
        handler.postDelayed(() -> { if (page == asked) page.open(game, "", this::uncover); }, away ? 0 : COVER_MS);
    }

    @Override
    protected void onResume() {
        super.onResume();
        seen = true;
        // Coming back without an answer means the browser was closed. onNewIntent runs before this.
        if (authCall != null) {
            fail(authCall, "cancelled", "Google sign-in was closed before it finished.");
            authCall = null;
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        if (request == NYT_SIGN_IN && nytCall != null) {
            try {
                settle(nytCall, true, new JSONObject().put("connected", result == RESULT_OK));
            } catch (JSONException e) {
                throw new IllegalStateException(e);
            }
            nytCall = null;
        } else if (request == CHOOSE_FILE && fileCallback != null) {
            fileCallback.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(result, data));
            fileCallback = null;
        } else if (request == NOTICES) {
            noticesChanged(noticesCall);
            noticesCall = null;
        }
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        web.evaluateJavascript("Boolean(window.CrosscheckBridge && CrosscheckBridge.back())", handled -> {
            if ("true".equals(handled)) return;
            String page = Uri.parse(String.valueOf(web.getUrl())).getLastPathSegment();
            boolean home = page == null || page.equals("index.html");
            // Going to the background keeps a running analysis and the loaded engine.
            if (home || !web.canGoBack()) moveTaskToBack(true);
            else web.goBack();
        });
    }

    @Override
    protected void onDestroy() {
        if (current == this) current = null;
        page.close();
        super.onDestroy();
    }
}
