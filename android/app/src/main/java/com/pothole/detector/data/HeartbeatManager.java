package com.pothole.detector.data;

import android.util.Log;

import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.HeartbeatResponse;
import com.pothole.detector.data.local.AuthPrefs;

import java.util.concurrent.Executors;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.TimeUnit;

import javax.inject.Inject;
import javax.inject.Singleton;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * HeartbeatManager — keeps presence ONLINE while the app is in the foreground.
 *
 * Design:
 *   - Uses a ScheduledExecutorService for lightweight, reliable periodic firing.
 *   - Sends POST /api/v1/presence/heartbeat every INTERVAL_SECONDS while started.
 *   - start() is called in Activity.onStart() → heartbeats begin immediately.
 *   - stop()  is called in Activity.onStop()  → heartbeats stop.
 *
 * This intentionally stops heartbeats when the app goes to background or is killed.
 * The backend will mark the entity OFFLINE after 60 seconds without a heartbeat.
 *
 * Security:
 *   - Token is read from AuthPrefs on each call — never cached in this class.
 *   - If the token is null (logged out), the heartbeat is a no-op.
 *   - The server uses its own clock for last_seen — client time is never trusted.
 *
 * Thread safety:
 *   - start() and stop() are synchronized.
 *   - Callbacks are fire-and-forget (failures are logged but not retried).
 */
@Singleton
public class HeartbeatManager {

    private static final String TAG = "HeartbeatManager";

    /** Interval between heartbeats in seconds. Must be < PRESENCE_TIMEOUT_SECONDS (60s). */
    private static final long INTERVAL_SECONDS = 25L;

    /** Initial delay before first heartbeat after start() is called. */
    private static final long INITIAL_DELAY_SECONDS = 5L;

    private final ApiService   apiService;
    private final AuthPrefs    authPrefs;

    private ScheduledExecutorService scheduler;
    private ScheduledFuture<?>       heartbeatFuture;
    private boolean                  isRunning = false;

    @Inject
    public HeartbeatManager(ApiService apiService, AuthPrefs authPrefs) {
        this.apiService = apiService;
        this.authPrefs  = authPrefs;
    }

    // ── Lifecycle ─────────────────────────────────────────────────────────────

    /**
     * Start sending heartbeats.
     * Safe to call multiple times — idempotent if already running.
     * Call from Activity.onStart() after confirming the user is logged in.
     */
    public synchronized void start() {
        if (isRunning) {
            Log.d(TAG, "Heartbeat already running — skipping start()");
            return;
        }
        if (!authPrefs.isLoggedIn()) {
            Log.d(TAG, "Not logged in — heartbeat will not start");
            return;
        }

        scheduler = Executors.newSingleThreadScheduledExecutor(r -> {
            Thread t = new Thread(r, "heartbeat-thread");
            t.setDaemon(true);
            return t;
        });

        heartbeatFuture = scheduler.scheduleAtFixedRate(
                this::sendHeartbeat,
                INITIAL_DELAY_SECONDS,
                INTERVAL_SECONDS,
                TimeUnit.SECONDS
        );

        isRunning = true;
        Log.i(TAG, "Heartbeat started — interval=" + INTERVAL_SECONDS + "s");
    }

    /**
     * Stop sending heartbeats.
     * Safe to call when not running — idempotent.
     * Call from Activity.onStop() so heartbeats stop when app goes to background.
     */
    public synchronized void stop() {
        if (!isRunning) return;

        if (heartbeatFuture != null) {
            heartbeatFuture.cancel(false);
            heartbeatFuture = null;
        }
        if (scheduler != null) {
            scheduler.shutdownNow();
            scheduler = null;
        }
        isRunning = false;
        Log.i(TAG, "Heartbeat stopped");
    }

    /** @return true if heartbeats are currently being sent */
    public synchronized boolean isRunning() {
        return isRunning;
    }

    // ── Heartbeat call ────────────────────────────────────────────────────────

    private void sendHeartbeat() {
        String token = authPrefs.getToken();
        if (token == null || token.isEmpty()) {
            Log.d(TAG, "No token — skipping heartbeat");
            stop();
            return;
        }

        String bearerToken = "Bearer " + token;
        apiService.heartbeat(bearerToken).enqueue(new Callback<HeartbeatResponse>() {
            @Override
            public void onResponse(Call<HeartbeatResponse> call, Response<HeartbeatResponse> response) {
                if (response.isSuccessful() && response.body() != null) {
                    Log.d(TAG, "Heartbeat OK — status=" + response.body().status
                            + " last_seen=" + response.body().lastSeen);
                } else {
                    // 401 means token expired/revoked — stop heartbeating
                    if (response.code() == 401 || response.code() == 403) {
                        Log.w(TAG, "Heartbeat 401/403 — stopping (token may be expired)");
                        stop();
                    } else {
                        Log.w(TAG, "Heartbeat failed — HTTP " + response.code()
                                + " (backend will timeout in 60s)");
                    }
                }
            }

            @Override
            public void onFailure(Call<HeartbeatResponse> call, Throwable t) {
                // Network error — log silently. Backend timeout will handle offline detection.
                Log.d(TAG, "Heartbeat network error (non-fatal): " + t.getMessage());
            }
        });
    }
}
