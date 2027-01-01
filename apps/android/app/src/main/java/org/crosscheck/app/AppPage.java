package org.crosscheck.app;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** The bundled web files in a web view, with answers to the calls that apps/shared/app.js makes. */
final class AppPage {
    /** What only the owner of the page can do: MainActivity on screen, Background without one. */
    interface Owner {
        /** Returns false for a call it doesn't know. */
        boolean run(int id, String name, JSONObject args);
        default void shown(WebView view) {}
        void gone();
        void openInBrowser(Uri url);
    }

    private static final long SAVE_MS = 1500;
    // Google reserves this host for files served by an app, so it can never be a real website.
    private static final String HOST = "appassets.androidplatform.net";
    private static final Map<String, String> TYPES = Map.of(
        "html", "text/html", "js", "text/javascript", "css", "text/css", "json", "application/json",
        "wasm", "application/wasm", "svg", "image/svg+xml", "png", "image/png", "ico", "image/x-icon", "txt", "text/plain");

    final WebView web;
    private final Context context;
    private final Owner owner;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newFixedThreadPool(4);
    private boolean closed;
    private boolean leaving;

    @SuppressLint("SetJavaScriptEnabled")
    AppPage(Context context, Owner owner, String address) {
        this.context = context;
        this.owner = owner;
        web = new WebView(context);
        web.setBackgroundColor(Color.TRANSPARENT);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.getSettings().setAllowFileAccess(false);
        web.getSettings().setAllowContentAccess(false);
        WebView.setWebContentsDebuggingEnabled(BuildConfig.DEBUG);
        web.setWebViewClient(new Pages());
        web.addJavascriptInterface(new Bridge(), "CrosscheckNative");
        web.loadUrl("https://" + HOST + address);
    }

    void script(String text) {
        if (!closed) web.evaluateJavascript(text, null);
    }

    /** Has the page look for finished games. Its reports carry the number, so an answer to an earlier request is known. */
    void check(int ask) {
        if (closed || leaving) return;
        web.evaluateJavascript("Boolean(window.CrosscheckBridge && (CrosscheckBridge.check(" + ask + "), true))", asked -> {
            // The page is still loading.
            if (!"true".equals(asked)) handler.postDelayed(() -> check(ask), 1000);
        });
    }

    /** Saves the analysis and then closes. Until then the page may send requests, but no longer report or notify. */
    void leave() {
        if (leaving) return;
        leaving = true;
        script("window.CrosscheckBridge && CrosscheckBridge.save()");
        handler.postDelayed(this::close, SAVE_MS);
    }

    /**
     * Opens a game, also when Android has only just started the app again and the page isn't there yet. `ready` runs
     * when the page shows its loading screen. It doesn't when another page has to load first (Owner.shown follows).
     */
    void open(String game, String hash, Runnable ready) {
        web.evaluateJavascript("window.CrosscheckBridge ? (CrosscheckBridge.open('" + game + "'), " +
            "document.documentElement.dataset.entry ? 'shown' : 'loading') : 'none'", opened -> {
            if (closed) return;
            if ("\"none\"".equals(opened)) web.loadUrl("https://" + HOST + "/?review=" + game + hash);
            else if ("\"shown\"".equals(opened)) afterDrawing(ready);
        });
    }

    /** Runs `next` once what the page shows now is on the screen. */
    void afterDrawing(Runnable next) {
        web.postVisualStateCallback(0, new WebView.VisualStateCallback() {
            @Override
            public void onComplete(long id) { next.run(); }
        });
    }

    void close() {
        if (closed) return;
        closed = true;
        worker.shutdown();
        web.destroy();
    }

    static boolean charging(Context context) {
        Intent battery = context.registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        return battery != null && battery.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0) != 0;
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
                    Map.of("Cache-Control", "no-cache"), context.getAssets().open("www" + path));
            } catch (IOException e) {
                return new WebResourceResponse("text/plain", "utf-8", 404, "Not Found", Map.of(), new ByteArrayInputStream(new byte[0]));
            }
        }

        @Override
        public void onPageCommitVisible(WebView view, String url) {
            owner.shown(view);
        }

        // The bridge is only for the bundled files: every other page opens in the browser.
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            if (HOST.equals(request.getUrl().getHost())) return false;
            owner.openInBrowser(request.getUrl());
            return true;
        }

        // Android can stop the page's process to free memory.
        @Override
        public boolean onRenderProcessGone(WebView view, RenderProcessGoneDetail detail) {
            if (leaving) close();
            else owner.gone();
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
                handler.post(() -> {
                    if (closed) return;
                    if (name.equals("nyt.get") || name.equals("web.request")) worker.execute(() -> request(id, name, args));
                    else if (!leaving) run(id, name, args);
                });
            } catch (JSONException e) {
                throw new IllegalArgumentException(e);
            }
        }
    }

    private void run(int id, String name, JSONObject args) {
        switch (name) {
            case "nyt.status" -> settle(id, true, connected());
            case "nyt.signOut" -> {
                Nyt.setConnected(context, false);
                CookieManager.getInstance().removeAllCookies(removed -> {
                    CookieManager.getInstance().flush();
                    settle(id, true, null);
                });
            }
            case "app.notify" -> {
                Notices.ready(context, args.optString("id"), args.optString("title"), args.optString("text"));
                settle(id, true, null);
            }
            case "app.opened" -> {
                Notices.opened(context, args.optString("id"));
                settle(id, true, null);
            }
            case "app.listed" -> {
                Map<String, String> fresh = new HashMap<>();
                Set<String> all = new HashSet<>(), analyzed = new HashSet<>();
                JSONArray games = args.optJSONArray("games");
                for (int i = 0; games != null && i < games.length(); i++) {
                    JSONObject game = games.optJSONObject(i);
                    if (game == null) continue;
                    all.add(game.optString("id"));
                    if (game.optBoolean("fresh")) fresh.put(game.optString("id"), game.optString("opponent"));
                    if (game.optBoolean("analyzed")) analyzed.add(game.optString("id"));
                }
                Notices.finished(context, fresh, all, analyzed);
                settle(id, true, null);
            }
            case "app.checked" -> {
                Background.checked(this, context, args.optInt("ask"), args.optBoolean("done"), args.optBoolean("refined"),
                    args.isNull("failed") ? null : args.optString("failed"));
                settle(id, true, null);
            }
            default -> {
                if (!owner.run(id, name, args)) fail(id, "unknown", "This app version cannot do that. Update the app.");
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
        // The check on a virtual phone has a stand-in for the website too.
        return Nyt.send(args.getString("method"), (BuildConfig.WEB_SITE.isEmpty() ? origin : BuildConfig.WEB_SITE) + path, headers, body);
    }

    JSONObject connected() {
        try {
            return new JSONObject().put("connected", Nyt.connected(context));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    void settle(int id, boolean ok, JSONObject value) {
        handler.post(() -> script("window.CrosscheckBridge && CrosscheckBridge.settle(" + id + "," + ok + "," + value + ")"));
    }

    void fail(int id, String code, String message) {
        try {
            settle(id, false, new JSONObject().put("code", code).put("message", message));
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }
}
