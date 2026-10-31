package com.pothole.detector.network;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import com.pothole.detector.PotholeFirebaseMessagingService;

import org.json.JSONObject;

import java.util.HashMap;
import java.util.Map;
import java.util.concurrent.TimeUnit;

import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.Response;
import okhttp3.WebSocket;
import okhttp3.WebSocketListener;

/**
 * Real-time notification WebSocket client.
 *
 * Connects to ws://<host>/ws/notifications?token=<JWT>
 * and fires showLocalNotification() whenever the backend pushes a notification event.
 *
 * Usage — from MainActivity / WorkerActivity:
 *
 *   client = new NotificationWebSocketClient(context, jwt);
 *   client.connect();
 *   ...
 *   client.disconnect();  // in onStop()
 *
 * Auto-reconnect: reconnects after 5 s on unexpected close.
 */
public class NotificationWebSocketClient {

    private static final String TAG        = "NotifWS";
    private static final int    RECONNECT_DELAY_MS = 5_000;

    private final Context context;
    private final String  jwt;

    private OkHttpClient okClient;
    private WebSocket    ws;
    private final Handler mainHandler = new Handler(Looper.getMainLooper());

    private volatile boolean stopped = false;

    /** Callback so activities can refresh badge / list on any notification event. */
    public interface OnNotificationListener {
        /** Called on the MAIN thread when a notification event arrives. */
        void onNotificationReceived(String title, String message, String notificationType);
    }

    private OnNotificationListener listener;

    public NotificationWebSocketClient(Context context, String jwt) {
        this.context = context.getApplicationContext();
        this.jwt     = jwt;
    }

    public void setListener(OnNotificationListener listener) {
        this.listener = listener;
    }

    // ── Connect ────────────────────────────────────────────────────────────────

    public void connect() {
        stopped = false;
        okClient = new OkHttpClient.Builder()
                .pingInterval(30, TimeUnit.SECONDS)
                .connectTimeout(15, TimeUnit.SECONDS)
                .readTimeout(90, TimeUnit.SECONDS)
                .build();

        String baseUrl = new com.pothole.detector.data.api.ApiConfig(context).getBaseUrl();
        // Convert http(s):// → ws(s)://
        String wsBase   = baseUrl
                .replace("https://", "wss://")
                .replace("http://",  "ws://");
        // Strip trailing slash
        if (wsBase.endsWith("/")) wsBase = wsBase.substring(0, wsBase.length() - 1);

        String url = wsBase + "/ws/notifications?token=" + jwt;
        Log.d(TAG, "Connecting to: " + url);

        Request request = new Request.Builder().url(url).build();
        ws = okClient.newWebSocket(request, new NotificationSocketListener());
    }

    // ── Disconnect ─────────────────────────────────────────────────────────────

    public void disconnect() {
        stopped = true;
        mainHandler.removeCallbacksAndMessages(null);
        if (ws != null) {
            ws.close(1000, "Activity stopped");
            ws = null;
        }
        if (okClient != null) {
            okClient.dispatcher().executorService().shutdown();
        }
    }

    // ── WebSocket listener ─────────────────────────────────────────────────────

    private class NotificationSocketListener extends WebSocketListener {

        @Override
        public void onOpen(WebSocket webSocket, Response response) {
            Log.d(TAG, "WebSocket connected (HTTP " + response.code() + ")");
        }

        @Override
        public void onMessage(WebSocket webSocket, String text) {
            Log.d(TAG, "WS message: " + text);
            try {
                JSONObject json = new JSONObject(text);
                String event = json.optString("event", "");

                if ("notification".equals(event)) {
                    String title   = json.optString("title",   "Pothole Alert");
                    String message = json.optString("message", "You have a new notification.");
                    String type    = json.optString("notification_type", "");
                    Map<String, String> extras = new HashMap<>();
                    copyExtra(json, extras, "notification_id");
                    copyExtra(json, extras, "notification_type");
                    copyExtra(json, extras, "complaint_id");
                    copyExtra(json, extras, "assignment_id");

                    // Show a system popup even when this screen is in the background.
                    PotholeFirebaseMessagingService.showLocalNotification(context, title, message, extras);

                    // Notify listener on main thread (badge refresh etc.)
                    if (listener != null) {
                        mainHandler.post(() -> listener.onNotificationReceived(title, message, type));
                    }
                }
                // keepalive and connected events are silently ignored
            } catch (Exception e) {
                Log.w(TAG, "Failed to parse WS message: " + e.getMessage());
            }
        }

        @Override
        public void onClosed(WebSocket webSocket, int code, String reason) {
            Log.d(TAG, "WebSocket closed: " + code + " / " + reason);
            scheduleReconnect();
        }

        @Override
        public void onFailure(WebSocket webSocket, Throwable t, Response response) {
            Log.w(TAG, "WebSocket failure: " + t.getMessage());
            scheduleReconnect();
        }
    }

    // ── Auto-reconnect ─────────────────────────────────────────────────────────

    private static void copyExtra(JSONObject json, Map<String, String> extras, String key) {
        String value = json.optString(key, "");
        if (!value.isEmpty() && !"null".equals(value)) extras.put(key, value);
    }

    private void scheduleReconnect() {
        if (stopped) return;
        Log.d(TAG, "Scheduling reconnect in " + RECONNECT_DELAY_MS + "ms");
        mainHandler.postDelayed(() -> {
            if (!stopped) {
                Log.d(TAG, "Reconnecting WebSocket...");
                connect();
            }
        }, RECONNECT_DELAY_MS);
    }
}
