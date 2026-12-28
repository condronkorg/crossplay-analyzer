package org.crosscheck.app;

import android.content.Context;
import android.content.SharedPreferences;
import android.webkit.CookieManager;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import org.json.JSONException;
import org.json.JSONObject;

/** Requests that use the NYT session. The session lives in the app's cookie store and never reaches a script. */
final class Nyt {
    static final class Response {
        final int status;
        final String body;

        Response(int status, String body) {
            this.status = status;
            this.body = body;
        }
    }

    private static final String SITE = BuildConfig.NYT_SITE;
    // The same client name that the website's server sends.
    private static final String USER_AGENT = "Crossplay/7955 CFNetwork Darwin";

    private Nyt() {}

    static String session() {
        String cookies = CookieManager.getInstance().getCookie(SITE);
        if (cookies == null) return null;
        for (String cookie : cookies.split(";")) {
            String[] parts = cookie.trim().split("=", 2);
            if (parts.length == 2 && parts[0].equals("NYT-S") && !parts[1].isEmpty()) return parts[1].replace("\"", "");
        }
        return null;
    }

    // NYT also gives signed-out visitors a session, so remember whether a player was found behind it.
    private static SharedPreferences state(Context context) {
        return context.getSharedPreferences("nyt", Context.MODE_PRIVATE);
    }

    static boolean connected(Context context) {
        return state(context).getBoolean("connected", false) && session() != null;
    }

    static void setConnected(Context context, boolean connected) {
        state(context).edit().putBoolean("connected", connected).apply();
        CookieManager.getInstance().flush();
    }

    static Response get(String path) throws IOException {
        if (!path.startsWith("/svc/games/")) throw new IOException("Unexpected NYT path");
        String session = session();
        if (session == null) return new Response(401, "");
        return send("GET", SITE + path, Map.of("Cookie", "NYT-S=" + session, "User-Agent", USER_AGENT), null);
    }

    /** True when the current session belongs to a signed-in Crossplay player. */
    static boolean hasPlayer() throws IOException {
        return player() != null;
    }

    /** The id of the signed-in Crossplay player, or null. */
    static String player() throws IOException {
        Response response = get("/svc/games/player");
        if (response.status != 200) return null;
        try {
            JSONObject player = new JSONObject(response.body).optJSONObject("player");
            String id = player == null || player.isNull("user_id") ? "" : player.optString("user_id");
            return id.isEmpty() || id.equals("0") ? null : id;
        } catch (JSONException e) {
            return null;
        }
    }

    static Response send(String method, String url, Map<String, String> headers, String body) throws IOException {
        HttpURLConnection connection = (HttpURLConnection) new URL(url).openConnection();
        try {
            connection.setConnectTimeout(15000);
            connection.setReadTimeout(60000);
            connection.setInstanceFollowRedirects(false);
            connection.setUseCaches(false);
            connection.setRequestMethod(method);
            connection.setRequestProperty("Accept", "application/json");
            for (Map.Entry<String, String> header : headers.entrySet()) {
                connection.setRequestProperty(header.getKey(), header.getValue());
            }
            if (body != null) {
                byte[] bytes = body.getBytes(StandardCharsets.UTF_8);
                connection.setDoOutput(true);
                connection.setFixedLengthStreamingMode(bytes.length);
                connection.setRequestProperty("Content-Type", "application/json");
                try (OutputStream out = connection.getOutputStream()) {
                    out.write(bytes);
                }
            }
            int status = connection.getResponseCode();
            InputStream stream = status >= 400 ? connection.getErrorStream() : connection.getInputStream();
            ByteArrayOutputStream result = new ByteArrayOutputStream();
            if (stream != null) {
                try (InputStream in = stream) {
                    byte[] buffer = new byte[16384];
                    for (int count; (count = in.read(buffer)) > 0; ) result.write(buffer, 0, count);
                }
            }
            return new Response(status, result.toString("UTF-8"));
        } finally {
            connection.disconnect();
        }
    }
}
