package com.pothole.detector.ui.worker;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.widget.ImageButton;
import android.widget.TextView;
import androidx.appcompat.app.AppCompatActivity;
import androidx.navigation.NavController;
import androidx.navigation.fragment.NavHostFragment;
import androidx.navigation.ui.NavigationUI;
import com.google.android.material.bottomnavigation.BottomNavigationView;
import com.pothole.detector.FcmTokenClient;
import com.pothole.detector.NotificationNavigator;
import com.pothole.detector.R;
import com.pothole.detector.WorkerDutyService;
import com.pothole.detector.data.HeartbeatManager;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.UnreadCountResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.ui.auth.AuthActivity;
import com.pothole.detector.ui.chatbot.ChatbotSessionStore;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.Map;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Entry point for field workers.
 * Hosts the Worker bottom navigation (Dashboard, My Jobs, Profile).
 * Presence heartbeat:
 *   - Started in onStart() — worker is ONLINE while app is in foreground.
 *   - Stopped in onStop() — backend will mark OFFLINE after 60s timeout.
 */
@AndroidEntryPoint
public class WorkerActivity extends AppCompatActivity {

    private static final String TAG = "WorkerActivity";

    @Inject HeartbeatManager heartbeatManager;
    @Inject ApiService        apiService;
    @Inject ChatbotSessionStore chatbotSessionStore;

    private AuthPrefs            prefs;
    private BottomNavigationView bottomNav;
    private int                  currentBadgeCount = 0;

    private NavController navController;
    private TextView notificationBadge;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // Guard: if not logged in as worker, redirect to auth
        prefs = new AuthPrefs(this);
        if (!prefs.isLoggedIn() || !prefs.isWorker()) {
            chatbotSessionStore.clear();
        prefs.clear();
            Intent intent = new Intent(this, AuthActivity.class);
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            startActivity(intent);
            finish();
            return;
        }

        setContentView(R.layout.activity_worker);

        NavHostFragment navHost = (NavHostFragment) getSupportFragmentManager()
                .findFragmentById(R.id.worker_nav_host);
        if (navHost == null) return;

        navController = navHost.getNavController();
        bottomNav = findViewById(R.id.worker_bottom_navigation);
        NavigationUI.setupWithNavController(bottomNav, navController);
        notificationBadge = findViewById(R.id.tv_notification_badge);
        ImageButton bell = findViewById(R.id.btn_notification_bell);
        bell.bringToFront();
        notificationBadge.bringToFront();
        bell.setOnClickListener(v -> navController.navigate(R.id.nav_worker_notifications));
        navController.addOnDestinationChangedListener((controller, dest, args) -> {
            boolean isChatbot = dest.getId() == R.id.nav_worker_chatbot;
            boolean hideBell = isChatbot || dest.getId() == R.id.nav_worker_notifications;
            bottomNav.setVisibility(isChatbot ? View.GONE : View.VISIBLE);
            bell.setVisibility(hideBell ? View.GONE : View.VISIBLE);
            if (hideBell) notificationBadge.setVisibility(View.GONE);
            else updateBadge(currentBadgeCount);
            View hostView = findViewById(R.id.worker_nav_host);
            if (hostView != null && hostView.getLayoutParams() instanceof android.view.ViewGroup.MarginLayoutParams) {
                android.view.ViewGroup.MarginLayoutParams lp =
                        (android.view.ViewGroup.MarginLayoutParams) hostView.getLayoutParams();
                lp.bottomMargin = isChatbot ? 0 : (int) (64 * getResources().getDisplayMetrics().density);
                hostView.setLayoutParams(lp);
            }
        });
        NotificationNavigator.open(navController, getIntent(), true);
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 42);
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        NotificationNavigator.open(navController, intent, true);
    }

    // ── Presence heartbeat + real-time notifications lifecycle ────────────────

    @Override
    protected void onStart() {
        super.onStart();
        registerFcmTokenIfNeeded();
        refreshNotificationBadge();
        Intent duty = new Intent(this, WorkerDutyService.class);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(duty);
        else startService(duty);
        Log.d(TAG, "onStart — worker duty service started");
    }

    @Override
    protected void onStop() {
        super.onStop();
        // The duty service keeps the heartbeat and assignment socket alive.
    }

    // ── Notification badge ────────────────────────────────────────────────────

    public void refreshNotificationBadge() {
        String token = prefs.getToken();
        if (token == null) return;
        apiService.getUnreadCount("Bearer " + token)
                  .enqueue(new Callback<UnreadCountResponse>() {
                      @Override
                      public void onResponse(Call<UnreadCountResponse> call,
                                             Response<UnreadCountResponse> response) {
                          if (response.isSuccessful() && response.body() != null) {
                              updateBadge(response.body().count);
                          }
                      }
                      @Override
                      public void onFailure(Call<UnreadCountResponse> call, Throwable t) {
                          Log.d(TAG, "Unread count fetch failed: " + t.getMessage());
                      }
                  });
    }

    private void updateBadge(int count) {
        currentBadgeCount = count;
        runOnUiThread(() -> {
            if (bottomNav == null) return;
            com.google.android.material.badge.BadgeDrawable badge =
                    bottomNav.getOrCreateBadge(R.id.nav_worker_profile);
            if (count > 0) { badge.setVisible(true);  badge.setNumber(count); }
            else           { badge.setVisible(false); }
            if (notificationBadge != null) {
                notificationBadge.setVisibility(count > 0 ? View.VISIBLE : View.GONE);
                notificationBadge.setText(count > 99 ? "99+" : String.valueOf(count));
            }
        });
    }

    public void decrementNotificationBadge() { updateBadge(Math.max(0, currentBadgeCount - 1)); }
    public void clearNotificationBadge()     { updateBadge(0); }

    // ── FCM token registration ────────────────────────────────────────────────

    private void registerFcmTokenIfNeeded() {
        String jwt = prefs.getToken();
        if (jwt != null) FcmTokenClient.fetchAndRegister(this, jwt, "worker");
    }

    // ── Logout ────────────────────────────────────────────────────────────────

    public void logout() {
        stopService(new Intent(this, WorkerDutyService.class));
        heartbeatManager.stop();
        String token = prefs.getToken();
        if (token != null) {
            String fcm = prefs.getFcmToken();
            if (fcm != null) {
                apiService.unregisterDeviceToken("Bearer " + token, fcm)
                        .enqueue(new Callback<Map<String, String>>() {
                            @Override public void onResponse(Call<Map<String, String>> call, Response<Map<String, String>> response) {}
                            @Override public void onFailure(Call<Map<String, String>> call, Throwable t) {}
                        });
            }
            apiService.workerLogout("Bearer " + token).enqueue(new Callback<Map<String, String>>() {
                @Override
                public void onResponse(Call<Map<String, String>> call,
                                       Response<Map<String, String>> response) {
                    Log.d(TAG, "Worker logout API: HTTP " + response.code());
                }
                @Override
                public void onFailure(Call<Map<String, String>> call, Throwable t) {
                    Log.d(TAG, "Worker logout API failed (non-fatal): " + t.getMessage());
                }
            });
        }
        chatbotSessionStore.clear();
        prefs.clear();
        Intent intent = new Intent(this, AuthActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        startActivity(intent);
        finish();
    }
}
