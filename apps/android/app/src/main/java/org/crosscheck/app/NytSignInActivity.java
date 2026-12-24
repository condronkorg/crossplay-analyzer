package org.crosscheck.app;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** NYT's own sign-in page. It closes by itself as soon as NYT recognizes the player. */
public final class NytSignInActivity extends Activity {
    static final String URL = "url";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private WebView web;
    private String checked;

    @Override
    @SuppressLint("SetJavaScriptEnabled")
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        setResult(RESULT_CANCELED);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.paper));
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        int space = Math.round(12 * getResources().getDisplayMetrics().density);
        bar.setPadding(space, space / 2, space / 2, space / 2);
        TextView hint = new TextView(this);
        hint.setText(R.string.nyt_hint);
        hint.setTextColor(getColor(R.color.ink));
        hint.setTextSize(13);
        bar.addView(hint, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button cancel = new Button(this, null, android.R.attr.borderlessButtonStyle);
        cancel.setText(R.string.cancel);
        cancel.setOnClickListener(view -> finish());
        bar.addView(cancel, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        root.addView(bar);

        web = new WebView(this);
        web.setBackgroundColor(Color.WHITE);
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, true);
        web.setWebViewClient(new WebViewClient());
        root.addView(web, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        setContentView(root);
        Screen.fitInsideSystemBars(this, root, getColor(R.color.paper));

        String url = getIntent().getStringExtra(URL);
        worker.execute(() -> {
            boolean ready = false;
            try {
                ready = Nyt.session() != null && Nyt.hasPlayer();
            } catch (IOException e) { /* the page below reports being offline */ }
            boolean done = ready;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                if (done) { succeed(); return; }
                // Drop an ended session first, or NYT can skip its sign-in form.
                CookieManager.getInstance().removeAllCookies(removed -> {
                    if (isDestroyed()) return;
                    web.loadUrl(url);
                    handler.postDelayed(this::check, 1500);
                });
            });
        });
    }

    // Ask NYT about each new session cookie once. Signing in replaces the cookie.
    private void check() {
        String session = Nyt.session();
        if (session == null || session.equals(checked)) {
            handler.postDelayed(this::check, 1000);
            return;
        }
        worker.execute(() -> {
            boolean found = false;
            try {
                found = Nyt.hasPlayer();
                checked = session;
            } catch (IOException e) { /* try the same session again */ }
            boolean done = found;
            runOnUiThread(() -> {
                if (isDestroyed()) return;
                if (done) succeed();
                else handler.postDelayed(this::check, 1000);
            });
        });
    }

    private void succeed() {
        Nyt.setConnected(this, true);
        setResult(RESULT_OK);
        finish();
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        if (web.canGoBack()) web.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        handler.removeCallbacksAndMessages(null);
        worker.shutdown();
        web.destroy();
        super.onDestroy();
    }
}
