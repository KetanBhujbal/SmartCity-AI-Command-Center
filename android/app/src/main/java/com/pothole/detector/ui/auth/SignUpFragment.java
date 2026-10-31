package com.pothole.detector.ui.auth;

import android.os.Bundle;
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
import com.pothole.detector.data.api.AuthRequest;
import com.pothole.detector.data.api.AuthResponse;
import com.pothole.detector.data.api.UserProfile;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentSignupBinding;
import dagger.hilt.android.AndroidEntryPoint;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

@AndroidEntryPoint
public class SignUpFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentSignupBinding binding;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentSignupBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        binding.btnSignUp.setOnClickListener(view -> attemptSignUp());

        binding.tvLogin.setOnClickListener(view ->
                Navigation.findNavController(v).navigate(R.id.action_signup_to_login));
    }

    private void attemptSignUp() {
        String name     = binding.etFullName.getText().toString().trim();
        String phone    = binding.etPhone.getText().toString().trim();
        String email    = binding.etEmail.getText().toString().trim();
        String password = binding.etPassword.getText().toString();
        String confirm  = binding.etConfirmPassword.getText().toString();

        // Validation
        if (name.isEmpty())    { showError("Please enter your full name"); return; }
        if (phone.isEmpty())   { showError("Please enter your mobile number"); return; }
        if (email.isEmpty())   { showError("Please enter your email"); return; }
        if (password.isEmpty()) { showError("Please enter a password"); return; }
        if (password.length() < 8) { showError("Password must be at least 8 characters"); return; }
        if (!password.equals(confirm)) { showError("Passwords do not match"); return; }

        setLoading(true);
        hideError();

        AuthRequest req = new AuthRequest(email, password, name, phone);

        apiService.register(req).enqueue(new Callback<UserProfile>() {
            @Override
            public void onResponse(@NonNull Call<UserProfile> call,
                                   @NonNull Response<UserProfile> response) {
                if (!isAdded()) return;

                if (response.isSuccessful()) {
                    // Registration succeeded — now auto-login
                    Toast.makeText(requireContext(), "Account created! Signing in…", Toast.LENGTH_SHORT).show();
                    autoLogin(email, password, name, phone);
                } else if (response.code() == 409) {
                    setLoading(false);
                    showError("Email already registered. Please sign in.");
                } else {
                    setLoading(false);
                    showError("Registration failed. Please try again.");
                }
            }

            @Override
            public void onFailure(@NonNull Call<UserProfile> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                showError("Network error: " + t.getMessage());
            }
        });
    }

    private void autoLogin(String email, String password, String name, String phone) {
        apiService.login(email, password).enqueue(new Callback<AuthResponse>() {
            @Override
            public void onResponse(@NonNull Call<AuthResponse> call,
                                   @NonNull Response<AuthResponse> response) {
                if (!isAdded()) return;
                setLoading(false);
                if (response.isSuccessful() && response.body() != null) {
                    String token = response.body().accessToken;
                    new AuthPrefs(requireContext()).saveSession(token, "", name, email, phone);
                    Toast.makeText(requireContext(), "Welcome, " + name + "!", Toast.LENGTH_SHORT).show();
                    ((AuthActivity) requireActivity()).startMain();
                } else {
                    // Account created but login failed — send to login screen
                    Navigation.findNavController(requireView()).navigate(R.id.action_signup_to_login);
                }
            }

            @Override
            public void onFailure(@NonNull Call<AuthResponse> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                Navigation.findNavController(requireView()).navigate(R.id.action_signup_to_login);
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
        binding.btnSignUp.setEnabled(!loading);
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
