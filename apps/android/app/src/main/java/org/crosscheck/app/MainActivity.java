package org.crosscheck.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.BroadcastReceiver;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.window.SplashScreenView;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONException;
import org.json.JSONObject;

/** Shows the bundled web files and answers the calls that apps/shared/app.js makes. */
public final class MainActivity extends Activity {
    // Google reserves this host for files served by an app, so it can never be a real website.
    private static final String HOST = "appassets.androidplatform.net";
    private static final int NYT_SIGN_IN = 1;
    private static final int CHOOSE_FILE = 2;
    private static final int LONGEST_LAUNCH_MS = 6000;
    private static final int NO_LAUNCH_SCREEN_MS = 600;
    private static final Map<String, String> TYPES = Map.of(
        "html", "text/html", "js", "text/javascript", "css", "text/css", "json", "application/json",
        "wasm", "application/wasm", "svg", "image/svg+xml", "png", "image/png", "ico", "image/x-icon", "txt", "text/plain");

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newFixedThreadPool(4);
    private FrameLayout root;
    private WebView web;
    private ValueCallback<Uri[]> fileCallback;
    private Integer nytCall;
    private Integer authCall;
    private View launchScreen;
    private boolean pageShown;
    private boolean launching;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        root = new FrameLayout(this);
        setContentView(root);
        Screen.fitInsideSystemBars(this, root, getColor(R.color.paper));
        if (Build.VERSION.SDK_INT >= 31) {
            android.util.Log.i("CrosscheckLaunch", "created");
            launching = true;
            getSplashScreen().setOnExitAnimationListener(screen -> {
                android.util.Log.i("CrosscheckLaunch", "launch screen handed over");
                launchScreen = screen;
                clearLaunchScreen();
            });
            handler.postDelayed(this::pageIsShown, LONGEST_LAUNCH_MS);
        }
        showWeb();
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
        android.util.Log.i("CrosscheckLaunch", "page shown");
        pageShown = true;
        clearLaunchScreen();
        // Android doesn't show a launch screen every time.
        handler.postDelayed(this::launchIsOver, NO_LAUNCH_SCREEN_MS);
    }

    private void launchIsOver() {
        if (!launching || launchScreen != null) return;
        android.util.Log.i("CrosscheckLaunch", "launch over");
        launching = false;
        web.evaluateJavascript("window.entryLaunchOver = true; window.entryLaunchDone && entryLaunchDone()", null);
    }

    // The launch screen centers its tile on the whole screen, the page on the part between the system bars.
    private void lineUpLoadingScreen(WebView view) {
        int[] place = new int[2];
        view.getLocationInWindow(place);
        float shift = getWindow().getDecorView().getHeight() / 2f - (place[1] + view.getHeight() / 2f);
        float pixels = shift / getResources().getDisplayMetrics().density;
        view.evaluateJavascript(String.format(Locale.ROOT,
            "document.documentElement.style.setProperty('--entry-shift', '%.2fpx')", pixels),
            done -> view.postVisualStateCallback(0, new WebView.VisualStateCallback() {
                @Override
                public void onComplete(long id) { pageIsShown(); }
            }));
    }

    @SuppressLint("SetJavaScriptEnabled")
    private void showWeb() {
        web = new WebView(this);
        web.setBackgroundColor(Color.TRANSPARENT);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Files());
        web.addJavascriptInterface(new Bridge(), "CrosscheckNative");
        root.addView(web, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));
        web.loadUrl("https://" + HOST + (launching ? "/#launch" : "/"));
    }

    private final class Pages extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri url = request.getUrl();
            if (!HOST.equals(url.getHost())) return null;
            String path = url.getPath() == null || url.getPath().equals("/") ? "/index.html" : url.getPath();
            String type = TYPES.getOrDefault(path.substring(path.lastIndexOf('.') + 1), "application/octet-stream");
            boolean text = type.startsWith("text/") || type.endsWith("json");
            try {
                return new WebResourceResponse(type, text ? "utf-8" : null, 200, "OK",
                    Map.of("Cache-Control", "no-cache"), getAssets().open("www" + path));
            } catch (IOException e) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", Map.of(), new ByteArrayInputStream(new byte[0]));
            }
        }

        @Override
        public void onPageCommitVisible(WebView view, String url) {
            android.util.Log.i("CrosscheckLaunch", "page visible");
            if (launching) lineUpLoadingScreen(view);
        }

        // The bridge is only for the bundled files: every other page opens in the browser.
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (HOST.equals(request.getUrl().getHost())) return false;
            openInBrowser(request.getUrl());
            return true;
        }

        // Android can stop the page's process to free memory. Start it again instead of closing the app.
        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            root.removeView(view);
            view.destroy();
            showWeb();
            return true;
        }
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

    private final class Bridge {
        @JavascriptInterface
        public void post(String text) {
            try {
                JSONObject message = new JSONObject(text);
                int id = message.getInt("id");
                String name = message.getString("name");
                JSONObject args = message.getJSONObject("args");
                if (name.equals("nyt.get") || name.equals("web.request")) worker.execute(() -> request(id, name, args));
                else handler.post(() -> run(id, name, args));
            } catch (JSONException e) {
                throw new IllegalArgumentException(e);
            }
        }
    }

    private void request(int id, String name, JSONObject args) {
        try {
            Nyt.Response response = name.equals("nyt.get") ? Nyt.get(args.getString("path")) : websiteRequest(args);
            settle(id, true, new JSONObject().put("status", response.status).put("body", response.body));
        } catch (IOException e) {
            fail(id, "offline", "Could not connect. Check your internet connection.");
        } catch (JSONException e) {
            fail(id, "invalid", "The app sent an invalid request.");
        }
    }

    private static Nyt.Response websiteRequest(JSONObject args) throws IOException, JSONException {
        String origin = args.getString("origin"), path = args.getString("path");
        if (!origin.startsWith("https://") || !path.startsWith("/api/crossplay/")) throw new JSONException("Unexpected address");
        Map<String, String> headers = new HashMap<>();
        JSONObject given = args.getJSONObject("headers");
        for (Iterator<String> names = given.keys(); names.hasNext(); ) {
            String header = names.next();
            headers.put(header, given.getString(header));
        }
        headers.put("Origin", origin);
        String body = args.isNull("body") ? null : args.getString("body");
        if (args.optBoolean("nytSession")) body = new JSONObject(body).put("nyt_s", Nyt.session()).toString();
        return Nyt.send(args.getString("method"), origin + path, headers, body);
    }

    private void run(int id, String name, JSONObject args) {
        switch (name) {
            case "nyt.status" -> settle(id, true, connected());
            case "nyt.signIn" -> {
                if (nytCall != null) settle(nytCall, true, connected());
                nytCall = id;
                startActivityForResult(new Intent(this, NytSignInActivity.class)
                    .putExtra(NytSignInActivity.URL, args.optString("url")), NYT_SIGN_IN);
            }
            case "nyt.signOut" -> {
                Nyt.setConnected(this, false);
                CookieManager.getInstance().removeAllCookies(removed -> {
                    CookieManager.getInstance().flush();
                    settle(id, true, null);
                });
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
                Intent battery = registerReceiver((BroadcastReceiver) null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
                boolean charging = battery != null && battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
                if (args.optBoolean("on") && charging) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                settle(id, true, null);
            }
            default -> fail(id, "unknown", "This app version cannot do that. Update the app.");
        }
    }

    private JSONObject connected() {
        try {
            return new JSONObject().put("connected", Nyt.connected(this));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private void settle(int id, boolean ok, JSONObject value) {
        String script = "window.CrosscheckBridge && CrosscheckBridge.settle(" + id + "," + ok + "," + value + ")";
        handler.post(() -> web.evaluateJavascript(script, null));
    }

    private void fail(int id, String code, String message) {
        try {
            settle(id, false, new JSONObject().put("code", code).put("message", message));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private void openInBrowser(Uri url) {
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
        Uri url = intent.getData();
        if (authCall == null || url == null || !"crosscheck".equals(url.getScheme())) return;
        try {
            settle(authCall, true, new JSONObject().put("url", url.toString()));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
        authCall = null;
    }

    @Override
    protected void onResume() {
        super.onResume();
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
        worker.shutdown();
        web.destroy();
        super.onDestroy();
    }
}
