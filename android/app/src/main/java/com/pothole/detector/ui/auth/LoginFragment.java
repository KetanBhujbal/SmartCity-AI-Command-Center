package com.pothole.detector.ui.auth;

import android.os.Bundle;
import android.text.TextUtils;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.AuthResponse;
import com.pothole.detector.data.api.UserProfile;
import com.pothole.detector.data.api.WorkerProfile;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentLoginBinding;
import dagger.hilt.android.AndroidEntryPoint;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Login fragment — handles both user and worker login.
 *
 * Flow:
 *   1. User enters credentials → try /auth/login (user)
 *   2. If that fails, silently try /auth/worker-login (worker)
 *   3. On success, check role from /me or /worker-me
 *   4. Route to MainActivity (user/admin) or WorkerActivity (worker)
 */
@AndroidEntryPoint
public class LoginFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentLoginBinding binding;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentLoginBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        binding.btnLogin.setOnClickListener(view -> attemptLogin());

        binding.tvSignUp.setOnClickListener(view ->
                Navigation.findNavController(v).navigate(R.id.action_login_to_signup));

        binding.tvForgotPassword.setOnClickListener(view ->
                Navigation.findNavController(v).navigate(R.id.action_login_to_forgot_password));
    }

    private void attemptLogin() {
        String identifier = binding.etEmail.getText().toString().trim();
        String password   = binding.etPassword.getText().toString();

        if (TextUtils.isEmpty(identifier)) { showError("Please enter your email or Worker ID"); return; }
        if (TextUtils.isEmpty(password))   { showError("Please enter your password"); return; }

        setLoading(true);
        hideError();

        // Try user login first
        apiService.login(identifier, password).enqueue(new Callback<AuthResponse>() {
            @Override
            public void onResponse(@NonNull Call<AuthResponse> call,
                                   @NonNull Response<AuthResponse> response) {
                if (!isAdded()) return;
                if (response.isSuccessful() && response.body() != null) {
                    // User login succeeded — fetch profile and route
                    String token = response.body().accessToken;
                    fetchUserProfileAndProceed(token);
                } else {
                    // Could be a worker — try worker login
                    tryWorkerLogin(identifier, password);
                }
            }

            @Override
            public void onFailure(@NonNull Call<AuthResponse> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                // Network error — try worker login anyway
                tryWorkerLogin(identifier, password);
            }
        });
    }

    private void tryWorkerLogin(String identifier, String password) {
        apiService.workerLogin(identifier, password).enqueue(new Callback<AuthResponse>() {
            @Override
            public void onResponse(@NonNull Call<AuthResponse> call,
                                   @NonNull Response<AuthResponse> response) {
                if (!isAdded()) return;
                if (response.isSuccessful() && response.body() != null) {
                    String token = response.body().accessToken;
                    fetchWorkerProfileAndProceed(token);
                } else {
                    setLoading(false);
                    showError("Incorrect email/Worker ID or password");
                }
            }

            @Override
            public void onFailure(@NonNull Call<AuthResponse> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                showError("Network error: " + t.getMessage());
            }
        });
    }

    // ── User profile fetch → MainActivity ─────────────────────────────────────

    private void fetchUserProfileAndProceed(String token) {
        apiService.me("Bearer " + token).enqueue(new Callback<UserProfile>() {
            @Override
            public void onResponse(@NonNull Call<UserProfile> call,
                                   @NonNull Response<UserProfile> response) {
                if (!isAdded()) return;
                setLoading(false);
                UserProfile profile = response.isSuccessful() ? response.body() : null;

                String name  = profile != null ? profile.fullName : "";
                String email = profile != null ? profile.email    : "";
                String phone = profile != null ? profile.phone    : "";
                String id    = profile != null ? profile.id       : "";
                String role  = profile != null ? profile.role     : "user";

                new AuthPrefs(requireContext())
                        .saveSessionWithRole(token, id, name, email, phone, role);
                Toast.makeText(requireContext(), "Welcome back, " + name + "!", Toast.LENGTH_SHORT).show();
                ((AuthActivity) requireActivity()).startMain();
            }

            @Override
            public void onFailure(@NonNull Call<UserProfile> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                new AuthPrefs(requireContext()).saveSession(token, "", "", "", "");
                ((AuthActivity) requireActivity()).startMain();
            }
        });
    }

    // ── Worker profile fetch → WorkerActivity ────────────────────────────────

    private void fetchWorkerProfileAndProceed(String token) {
        apiService.workerMe("Bearer " + token).enqueue(new Callback<WorkerProfile>() {
            @Override
            public void onResponse(@NonNull Call<WorkerProfile> call,
                                   @NonNull Response<WorkerProfile> response) {
                if (!isAdded()) return;
                setLoading(false);
                WorkerProfile profile = response.isSuccessful() ? response.body() : null;

                String name   = profile != null ? profile.fullName : "";
                String email  = profile != null ? profile.email    : "";
                String mobile = profile != null ? profile.mobile   : "";
                String id     = profile != null ? profile.id       : "";
                String wId    = profile != null ? profile.workerId : "";
                String wType  = profile != null ? profile.workerType : "";
                String area   = profile != null ? profile.area : "";
                String spec   = profile != null ? profile.specialization : "";

                new AuthPrefs(requireContext())
                        .saveWorkerSession(token, id, wId, name, email, mobile, wType, area, spec);
                Toast.makeText(requireContext(), "Welcome, Worker " + wId + "!", Toast.LENGTH_SHORT).show();
                ((AuthActivity) requireActivity()).startWorker();
            }

            @Override
            public void onFailure(@NonNull Call<WorkerProfile> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                // Save minimal session and proceed to worker activity
                new AuthPrefs(requireContext())
                        .saveWorkerSession(token, "", "", "", "", "");
                ((AuthActivity) requireActivity()).startWorker();
            }
        });
    }

    private void showError(String msg) {
        binding.tvError.setText(msg);
        binding.tvError.setVisibility(View.VISIBLE);
    }

    private void hideError() { binding.tvError.setVisibility(View.GONE); }

    private void setLoading(boolean loading) {
        binding.progressBar.setVisibility(loading ? View.VISIBLE : View.GONE);
        binding.btnLogin.setEnabled(!loading);
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
