package com.pothole.detector;

import android.Manifest;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Bundle;
import android.util.Log;
import android.view.View;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.activity.OnBackPressedCallback;
import androidx.appcompat.app.AppCompatActivity;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.NavController;
import androidx.navigation.NavDestination;
import androidx.navigation.fragment.NavHostFragment;
import androidx.navigation.ui.NavigationUI;
import com.pothole.detector.data.HeartbeatManager;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.ActivityMainBinding;
import com.pothole.detector.network.NotificationWebSocketClient;
import com.pothole.detector.ui.DetectionViewModel;
import com.pothole.detector.ui.chatbot.ChatbotSessionStore;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;
import com.pothole.detector.data.api.ApiService;

@AndroidEntryPoint
public class MainActivity extends AppCompatActivity {

    private static final String TAG = "MainActivity";

    @Inject HeartbeatManager heartbeatManager;
    @Inject ApiService        apiService;
    @Inject ChatbotSessionStore chatbotSessionStore;

    private ActivityMainBinding  binding;
    private NavController        navController;
    private DetectionViewModel   detectionViewModel;
    private AuthPrefs            authPrefs;

    /** Real-time notification WebSocket client. */
    private NotificationWebSocketClient notifWsClient;

    private static final Set<Integer> TOP_LEVEL = new HashSet<>(Arrays.asList(
            R.id.nav_home,
            R.id.nav_history,
            R.id.nav_map,
            R.id.nav_location,
            R.id.nav_profile
    ));

    private static final Set<Integer> IMMERSIVE = new HashSet<>(Arrays.asList(
            R.id.nav_camera,
            R.id.nav_gallery,
            R.id.nav_detect,
            R.id.nav_result,
            R.id.nav_chatbot
    ));

    private long lastBackPress = 0L;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        authPrefs = new AuthPrefs(this);
        if (!authPrefs.isLoggedIn()) {
            startActivity(new Intent(this, com.pothole.detector.ui.auth.AuthActivity.class));
            finish();
            return;
        }

        binding = ActivityMainBinding.inflate(getLayoutInflater());
        setContentView(binding.getRoot());

        NavHostFragment navHostFragment = (NavHostFragment) getSupportFragmentManager()
                .findFragmentById(R.id.nav_host_fragment);
        navController = navHostFragment.getNavController();
        detectionViewModel = new ViewModelProvider(this).get(DetectionViewModel.class);

        NavigationUI.setupWithNavController(binding.bottomNavigation, navController);
        binding.btnNotificationBell.bringToFront();
        binding.tvNotificationBadge.bringToFront();
        binding.btnNotificationBell.setOnClickListener(v -> navController.navigate(R.id.nav_notifications));
        NotificationNavigator.open(navController, getIntent(), false);
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, 41);
        }

        navController.addOnDestinationChangedListener((controller, dest, args) -> {
            boolean hideNav = IMMERSIVE.contains(dest.getId());
            boolean hideBell = hideNav || dest.getId() == R.id.nav_notifications;
            binding.bottomNavigation.setVisibility(hideNav ? View.GONE : View.VISIBLE);
            binding.btnNotificationBell.setVisibility(hideBell ? View.GONE : View.VISIBLE);
            if (hideBell) binding.tvNotificationBadge.setVisibility(View.GONE);
            else updateBadge(currentBadgeCount);
            ViewGroup.MarginLayoutParams lp =
                    (ViewGroup.MarginLayoutParams) binding.navHostFragment.getLayoutParams();
            lp.bottomMargin = hideNav ? 0 : (int) (64 * getResources().getDisplayMetrics().density);
            binding.navHostFragment.setLayoutParams(lp);
        });

        getOnBackPressedDispatcher().addCallback(this, new OnBackPressedCallback(true) {
            @Override
            public void handleOnBackPressed() {
                NavDestination current = navController.getCurrentDestination();
                if (current == null) {
                    finish();
                    return;
                }
                int id = current.getId();
                // Immersive flow (camera/gallery → detect → result) always returns to Home
                // and clears the detection session so auto-forward does not re-trigger.
                if (IMMERSIVE.contains(id)) {
                    detectionViewModel.clearSession();
                    boolean atHome = navController.popBackStack(R.id.nav_home, false);
                    if (!atHome) {
                        navController.navigate(R.id.nav_home);
                    }
                    return;
                }
                if (TOP_LEVEL.contains(id)) {
                    if (id == R.id.nav_home) {
                        long now = System.currentTimeMillis();
                        if (now - lastBackPress < 2000) {
                            finish();
                        } else {
                            lastBackPress = now;
                            Toast.makeText(MainActivity.this,
                                    "Press back again to exit", Toast.LENGTH_SHORT).show();
                        }
                    } else {
                        navController.navigate(R.id.nav_home);
                    }
                } else {
                    if (!navController.popBackStack()) {
                        navController.navigate(R.id.nav_home);
                    }
                }
            }
        });
    }

    // ── Presence heartbeat + real-time notifications lifecycle ────────────────

    @Override
    protected void onStart() {
        super.onStart();
        heartbeatManager.start();
        Log.d(TAG, "onStart — heartbeat started");

        registerFcmTokenIfNeeded();
        refreshNotificationBadge();

        ensureNotificationSocket();
    }

    /** Stay connected while the app is only switched away, so a popup can still arrive. */
    private void ensureNotificationSocket() {
        if (notifWsClient != null) return;
        String jwt = authPrefs.getToken();
        if (jwt == null) return;
        notifWsClient = new NotificationWebSocketClient(this, jwt);
        notifWsClient.setListener((title, message, type) -> refreshNotificationBadge());
        notifWsClient.connect();
        Log.d(TAG, "notification WebSocket connected");
    }

    @Override
    protected void onStop() {
        super.onStop();
        heartbeatManager.stop();
        Log.d(TAG, "onStop — heartbeat stopped");
    }

    @Override
    protected void onDestroy() {
        if (notifWsClient != null) {
            notifWsClient.disconnect();
            notifWsClient = null;
        }
        super.onDestroy();
    }

    // ── Navigation ────────────────────────────────────────────────────────────

    @Override
    public boolean onSupportNavigateUp() {
        return navController.navigateUp() || super.onSupportNavigateUp();
    }

    // ── Notification badge ────────────────────────────────────────────────────

    private int currentBadgeCount = 0;

    /** Fetch unread count from backend and update the badge. */
    public void refreshNotificationBadge() {
        String token = authPrefs.getToken();
        if (token == null) return;

        apiService.getUnreadCount("Bearer " + token)
                  .enqueue(new Callback<com.pothole.detector.data.api.UnreadCountResponse>() {
                      @Override
                      public void onResponse(
                              Call<com.pothole.detector.data.api.UnreadCountResponse> call,
                              Response<com.pothole.detector.data.api.UnreadCountResponse> response) {
                          if (response.isSuccessful() && response.body() != null) {
                              updateBadge(response.body().count);
                          }
                      }
                      @Override
                      public void onFailure(
                              Call<com.pothole.detector.data.api.UnreadCountResponse> call,
                              Throwable t) {
                          Log.d(TAG, "Unread count fetch failed: " + t.getMessage());
                      }
                  });
    }

    private void updateBadge(int count) {
        currentBadgeCount = count;
        runOnUiThread(() -> {
            // Update bottom nav badge on Profile item (nearest to notifications)
            com.google.android.material.badge.BadgeDrawable badge =
                    binding.bottomNavigation.getOrCreateBadge(R.id.nav_profile);
            if (count > 0) {
                badge.setVisible(true);
                badge.setNumber(count);
            } else {
                badge.setVisible(false);
            }
            if (count > 0) {
                binding.tvNotificationBadge.setVisibility(View.VISIBLE);
                binding.tvNotificationBadge.setText(count > 99 ? "99+" : String.valueOf(count));
            } else {
                binding.tvNotificationBadge.setVisibility(View.GONE);
            }
        });
    }

    public void decrementNotificationBadge() {
        updateBadge(Math.max(0, currentBadgeCount - 1));
    }

    public void clearNotificationBadge() {
        updateBadge(0);
    }

    // ── FCM token registration ────────────────────────────────────────────────

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        NotificationNavigator.open(navController, intent, false);
    }

    private void registerFcmTokenIfNeeded() {
        String jwt = authPrefs.getToken();
        if (jwt != null) FcmTokenClient.fetchAndRegister(this, jwt, "user");
    }

    // ── Logout ────────────────────────────────────────────────────────────────

    /**
     * Programmatic logout — calls /auth/logout on backend (sets OFFLINE),
     * stops heartbeat, clears local session, and redirects to AuthActivity.
     *
     * Can be called from ProfileFragment or anywhere that needs to trigger logout.
     */
    public void performLogout() {
        heartbeatManager.stop();

        String token = authPrefs.getToken();
        if (token != null) {
            String fcm = authPrefs.getFcmToken();
            if (fcm != null) {
                apiService.unregisterDeviceToken("Bearer " + token, fcm)
                        .enqueue(new Callback<Map<String, String>>() {
                            @Override public void onResponse(Call<Map<String, String>> call, Response<Map<String, String>> response) {}
                            @Override public void onFailure(Call<Map<String, String>> call, Throwable t) {}
                        });
            }
            // Fire-and-forget — presence backend will handle timeout anyway
            apiService.logout("Bearer " + token).enqueue(new Callback<Map<String, String>>() {
                @Override
                public void onResponse(Call<Map<String, String>> call,
                                       Response<Map<String, String>> response) {
                    Log.d(TAG, "Logout API call: HTTP " + response.code());
                }
                @Override
                public void onFailure(Call<Map<String, String>> call, Throwable t) {
                    Log.d(TAG, "Logout API call failed (non-fatal): " + t.getMessage());
                }
            });
        }

        chatbotSessionStore.clear();
        authPrefs.clear();
        Intent intent = new Intent(this, com.pothole.detector.ui.auth.AuthActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        startActivity(intent);
        finish();
    }
}
