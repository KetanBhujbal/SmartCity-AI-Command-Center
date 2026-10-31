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
import com.pothole.detector.data.api.ForgotPasswordRequest;
import com.pothole.detector.databinding.FragmentForgotPasswordBinding;
import dagger.hilt.android.AndroidEntryPoint;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Forgot Password screen — lets the user reset their password by providing
 * their registered email and a new password.
 *
 * No email/OTP flow: the backend directly updates the password hash.
 * This is intentional for a self-contained college project without an SMTP server.
 */
@AndroidEntryPoint
public class ForgotPasswordFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentForgotPasswordBinding binding;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentForgotPasswordBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        binding.tvBack.setOnClickListener(view ->
                Navigation.findNavController(v).navigateUp());

        binding.btnReset.setOnClickListener(view -> attemptReset(v));
    }

    private void attemptReset(View v) {
        String email           = binding.etEmail.getText().toString().trim();
        String newPassword     = binding.etNewPassword.getText().toString();
        String confirmPassword = binding.etConfirmPassword.getText().toString();

        if (TextUtils.isEmpty(email)) {
            showError("Please enter your email address");
            return;
        }
        if (TextUtils.isEmpty(newPassword)) {
            showError("Please enter a new password");
            return;
        }
        if (newPassword.length() < 6) {
            showError("Password must be at least 6 characters");
            return;
        }
        if (!newPassword.equals(confirmPassword)) {
            showError("Passwords do not match");
            return;
        }

        setLoading(true);
        hideError();

        ForgotPasswordRequest request = new ForgotPasswordRequest(email, newPassword);
        apiService.forgotPassword(request).enqueue(new Callback<Void>() {
            @Override
            public void onResponse(@NonNull Call<Void> call, @NonNull Response<Void> response) {
                if (!isAdded()) return;
                setLoading(false);
                if (response.isSuccessful()) {
                    Toast.makeText(requireContext(),
                            "Password reset! Please sign in with your new password.",
                            Toast.LENGTH_LONG).show();
                    // Navigate back to login, clearing the back stack
                    Navigation.findNavController(v).navigate(R.id.action_forgot_to_login);
                } else if (response.code() == 403) {
                    showError("Account is disabled. Contact support.");
                } else {
                    showError("Reset failed. Please check your email and try again.");
                }
            }

            @Override
            public void onFailure(@NonNull Call<Void> call, @NonNull Throwable t) {
                if (!isAdded()) return;
                setLoading(false);
                showError("Network error: " + t.getMessage());
            }
        });
    }

    private void showError(String msg) {
        binding.tvError.setText(msg);
        binding.tvError.setVisibility(View.VISIBLE);
    }

    private void hideError() {
        binding.tvError.setVisibility(View.GONE);
    }

    private void setLoading(boolean loading) {
        binding.progressBar.setVisibility(loading ? View.VISIBLE : View.GONE);
        binding.btnReset.setEnabled(!loading);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}
