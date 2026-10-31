package com.pothole.detector.ui.auth;

import android.content.Intent;
import android.os.Bundle;
import android.text.InputType;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import androidx.appcompat.app.AlertDialog;
import androidx.appcompat.app.AppCompatActivity;
import androidx.navigation.NavController;
import androidx.navigation.fragment.NavHostFragment;
import com.pothole.detector.MainActivity;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiConfig;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.HealthResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.ui.worker.WorkerActivity;
import dagger.hilt.android.AndroidEntryPoint;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Hosts Login and SignUp fragments.
 * On launch:
 *   - If user already logged in: route by role → MainActivity or WorkerActivity
 *   - Otherwise: show login screen
 * Pings backend on start to detect connectivity issues early.
 */
@AndroidEntryPoint
public class AuthActivity extends AppCompatActivity {

    @Inject ApiConfig  apiConfig;
    @Inject ApiService apiService;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        // If already logged in, route by role immediately
        AuthPrefs prefs = new AuthPrefs(this);
        if (prefs.isLoggedIn()) {
            if (prefs.isWorker()) {
                startWorker();
            } else {
                startMain();
            }
            return;
        }

        setContentView(R.layout.activity_auth);

        // Inflate nav graph
        NavHostFragment navHost = (NavHostFragment) getSupportFragmentManager()
                .findFragmentById(R.id.auth_nav_host);
        if (navHost != null) {
            navHost.getNavController().setGraph(R.navigation.nav_auth);
        }

        // Ping backend silently
        pingBackend();
    }

    // ── Backend ping ──────────────────────────────────────────────────────────

    private void pingBackend() {
        apiService.healthCheck().enqueue(new Callback<HealthResponse>() {
            @Override
            public void onResponse(Call<HealthResponse> call, Response<HealthResponse> response) {
                // Connected — login screen is already visible
            }

            @Override
            public void onFailure(Call<HealthResponse> call, Throwable t) {
                if (isFinishing() || isDestroyed()) return;
                runOnUiThread(() -> showUrlFixDialog(t.getMessage()));
            }
        });
    }

    /**
     * Shows a dialog that lets the user fix the backend URL.
     */
    private void showUrlFixDialog(String errorMessage) {
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        layout.setPadding(pad, pad / 2, pad, 0);

        TextView tvError = new TextView(this);
        tvError.setText("⚠ Cannot reach backend:\n" + errorMessage);
        tvError.setTextColor(0xFFEF4444);
        tvError.setPadding(0, 0, 0, pad / 2);
        layout.addView(tvError);

        EditText etUrl = new EditText(this);
        etUrl.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        etUrl.setHint("e.g. http://192.168.1.5:8000/");
        etUrl.setText(apiConfig.getBaseUrl());
        etUrl.selectAll();
        layout.addView(etUrl);

        TextView tvHint = new TextView(this);
        tvHint.setText("Run  ipconfig  on your PC to find its Wi-Fi IP.");
        tvHint.setTextSize(11);
        tvHint.setPadding(0, pad / 4, 0, 0);
        layout.addView(tvHint);

        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle("Backend Not Reachable")
                .setView(layout)
                .setCancelable(true)
                .setPositiveButton("Save & Retry", null)
                .setNegativeButton("Dismiss", null)
                .create();

        dialog.setOnShowListener(d -> {
            ProgressBar spinner = new ProgressBar(this, null,
                    android.R.attr.progressBarStyleSmall);
            spinner.setVisibility(View.GONE);
            layout.addView(spinner);

            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(btn -> {
                String newUrl = etUrl.getText().toString().trim();
                if (newUrl.isEmpty() || !newUrl.startsWith("http")) {
                    etUrl.setError("Must start with http:// or https://");
                    return;
                }
                apiConfig.setBaseUrl(newUrl);
                tvError.setText("Testing " + newUrl + " …");
                tvError.setTextColor(0xFF94A3B8);
                spinner.setVisibility(View.VISIBLE);
                btn.setEnabled(false);

                apiService.healthCheck().enqueue(new Callback<HealthResponse>() {
                    @Override
                    public void onResponse(Call<HealthResponse> call,
                                           Response<HealthResponse> response) {
                        if (isFinishing() || isDestroyed()) return;
                        runOnUiThread(() -> {
                            spinner.setVisibility(View.GONE);
                            if (response.isSuccessful() && response.body() != null) {
                                tvError.setText("✓ Connected! You can log in now.");
                                tvError.setTextColor(0xFF22C55E);
                                dialog.getButton(AlertDialog.BUTTON_POSITIVE)
                                        .postDelayed(dialog::dismiss, 1200);
                            } else {
                                tvError.setText("✗ Server returned HTTP " + response.code());
                                tvError.setTextColor(0xFFEF4444);
                                btn.setEnabled(true);
                            }
                        });
                    }

                    @Override
                    public void onFailure(Call<HealthResponse> call, Throwable t) {
                        if (isFinishing() || isDestroyed()) return;
                        runOnUiThread(() -> {
                            spinner.setVisibility(View.GONE);
                            tvError.setText("✗ " + t.getMessage());
                            tvError.setTextColor(0xFFEF4444);
                            btn.setEnabled(true);
                        });
                    }
                });
            });
        });

        dialog.show();
    }

    /** Launch MainActivity (user/admin) and finish this one. */
    public void startMain() {
        Intent intent = new Intent(this, MainActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        copyNotificationExtras(getIntent(), intent);
        startActivity(intent);
        finish();
    }

    /** Launch WorkerActivity and finish this one. */
    public void startWorker() {
        Intent intent = new Intent(this, WorkerActivity.class);
        intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
        copyNotificationExtras(getIntent(), intent);
        startActivity(intent);
        finish();
    }

    private void copyNotificationExtras(Intent from, Intent to) {
        if (from == null) return;
        for (String key : new String[]{"complaint_id", "assignment_id", "notification_id", "notification_type"}) {
            String value = from.getStringExtra(key);
            if (value != null && !value.isEmpty()) to.putExtra(key, value);
        }
    }
}
