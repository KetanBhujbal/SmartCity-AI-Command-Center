package com.pothole.detector.ui.fragments;

import android.content.Intent;
import android.os.Bundle;
import android.view.*;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.navigation.Navigation;

import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.PaginatedReportsResponse;
import com.pothole.detector.data.api.UserProfile;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentProfileBinding;
import com.pothole.detector.ui.ThemeStore;
import com.pothole.detector.ui.auth.AuthActivity;

import dagger.hilt.android.AndroidEntryPoint;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

import javax.inject.Inject;

/**
 * User profile screen — displays name, email, phone, role badge,
 * activity stats (total reports / resolved), a settings shortcut, and logout.
 */
@AndroidEntryPoint
public class ProfileFragment extends Fragment {

    @Inject ApiService  apiService;
    private AuthPrefs   authPrefs;

    private FragmentProfileBinding binding;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentProfileBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        authPrefs = new AuthPrefs(requireContext());

        populateLocalProfile();
        fetchRemoteProfileAndStats();

        boolean dark = ThemeStore.isDark(requireContext());
        binding.tvThemeMode.setText(dark ? "Dark mode" : "White mode");
        binding.switchDark.setChecked(dark);
        binding.switchDark.setOnCheckedChangeListener((button, checked) -> {
            if (checked == ThemeStore.isDark(requireContext())) return;
            binding.tvThemeMode.setText(checked ? "Dark mode" : "White mode");
            ThemeStore.setDark(requireContext(), checked);
        });

        // Settings shortcut
        binding.btnGoToSettings.setOnClickListener(__ ->
            Navigation.findNavController(v).navigate(R.id.nav_settings)
        );

        // Logout
        binding.btnLogout.setOnClickListener(__ -> logout());
    }

    // ── Populate from cached prefs (instant, no network) ─────────────────────

    private void populateLocalProfile() {
        String name  = authPrefs.getName();
        String email = authPrefs.getEmail();
        String phone = authPrefs.getPhone();
        String role  = authPrefs.getRole();
        String uid   = authPrefs.getUserId();

        // Initials avatar
        String initials = "U";
        if (name != null && !name.isEmpty()) {
            String[] parts = name.trim().split("\\s+");
            if (parts.length >= 2) {
                initials = String.valueOf(parts[0].charAt(0)).toUpperCase()
                         + String.valueOf(parts[1].charAt(0)).toUpperCase();
            } else {
                initials = String.valueOf(parts[0].charAt(0)).toUpperCase();
            }
        }
        binding.tvAvatarInitials.setText(initials);

        binding.tvProfileName.setText(name != null && !name.isEmpty() ? name : "—");
        binding.tvProfileEmail.setText(email != null && !email.isEmpty() ? email : "—");
        binding.tvProfilePhone.setText(phone != null && !phone.isEmpty() ? phone : "Not provided");

        // Short user ID
        if (uid != null && uid.length() > 8) {
            binding.tvProfileUserId.setText(uid.substring(0, 8).toUpperCase() + "…");
        } else {
            binding.tvProfileUserId.setText(uid != null ? uid : "—");
        }

        // Role badge
        String roleBadge = "USER";
        if ("admin".equalsIgnoreCase(role))  roleBadge = "ADMIN";
        else if ("user".equalsIgnoreCase(role)) roleBadge = "USER";
        binding.tvProfileRole.setText(roleBadge);

        // Presence badge — if this fragment is visible, the app is active and heartbeats are running
        // Show 🟢 Online to reflect the user's real-time presence
        if (binding.tvPresenceStatus != null) {
            binding.tvPresenceStatus.setText("🟢 Online");
        }
    }

    // ── Fetch fresh profile + stats from backend ──────────────────────────────

    private void fetchRemoteProfileAndStats() {
        String token = "Bearer " + authPrefs.getToken();

        // Refresh profile from server
        apiService.me(token).enqueue(new Callback<UserProfile>() {
            @Override
            public void onResponse(@NonNull Call<UserProfile> c,
                                   @NonNull Response<UserProfile> r) {
                if (!isAdded() || r.body() == null) return;
                UserProfile p = r.body();
                requireActivity().runOnUiThread(() -> {
                    // Update prefs with fresh data
                    authPrefs.saveSessionWithRole(
                        authPrefs.getToken(), p.id,
                        p.fullName != null ? p.fullName : "",
                        p.email    != null ? p.email    : "",
                        p.phone    != null ? p.phone    : "",
                        p.role     != null ? p.role     : "user"
                    );
                    populateLocalProfile();
                });
            }
            @Override
            public void onFailure(@NonNull Call<UserProfile> c, @NonNull Throwable t) { /* silent */ }
        });

        // Fetch user's total reports (page 1, size 1 — we only need `total`)
        apiService.listReports(token, null, null, null, 1, 1)
            .enqueue(new Callback<PaginatedReportsResponse>() {
                @Override
                public void onResponse(@NonNull Call<PaginatedReportsResponse> c,
                                       @NonNull Response<PaginatedReportsResponse> r) {
                    if (!isAdded() || r.body() == null) return;
                    int total = r.body().total;
                    requireActivity().runOnUiThread(() ->
                        binding.tvStatReports.setText(String.valueOf(total)));
                }
                @Override
                public void onFailure(@NonNull Call<PaginatedReportsResponse> c, @NonNull Throwable t) { /* silent */ }
            });

        // Fetch resolved count
        apiService.listReports(token, null, "resolved", null, 1, 1)
            .enqueue(new Callback<PaginatedReportsResponse>() {
                @Override
                public void onResponse(@NonNull Call<PaginatedReportsResponse> c,
                                       @NonNull Response<PaginatedReportsResponse> r) {
                    if (!isAdded() || r.body() == null) return;
                    int resolved = r.body().total;
                    requireActivity().runOnUiThread(() ->
                        binding.tvStatResolved.setText(String.valueOf(resolved)));
                }
                @Override
                public void onFailure(@NonNull Call<PaginatedReportsResponse> c, @NonNull Throwable t) { /* silent */ }
            });
    }

    // ── Logout ─────────────────────────────────────────────────────────────────

    private void logout() {
        // Delegate to MainActivity which calls /auth/logout API + stops heartbeat
        if (getActivity() instanceof com.pothole.detector.MainActivity) {
            ((com.pothole.detector.MainActivity) getActivity()).performLogout();
        } else {
            // Fallback
            authPrefs.clear();
            Toast.makeText(getContext(), "Signed out", Toast.LENGTH_SHORT).show();
            Intent intent = new Intent(requireActivity(), com.pothole.detector.ui.auth.AuthActivity.class);
            intent.setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            startActivity(intent);
            requireActivity().finish();
        }
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
