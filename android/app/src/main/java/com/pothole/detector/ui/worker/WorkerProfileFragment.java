package com.pothole.detector.ui.worker;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.ui.ThemeStore;
import com.pothole.detector.databinding.FragmentWorkerProfileBinding;
import dagger.hilt.android.AndroidEntryPoint;

/**
 * Shows the logged-in worker's profile info and a Sign Out button.
 */
@AndroidEntryPoint
public class WorkerProfileFragment extends Fragment {

    private FragmentWorkerProfileBinding binding;
    private AuthPrefs prefs;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentWorkerProfileBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        prefs = new AuthPrefs(requireContext());

        // Populate from cached prefs (no extra API call needed)
        String name     = prefs.getName();
        String workerId = prefs.getWorkerIdStr();
        String email    = prefs.getEmail();
        String mobile   = prefs.getPhone();

        // Avatar initials (up to 2 chars)
        String initials = "";
        if (name != null && !name.isEmpty()) {
            String[] parts = name.trim().split("\\s+");
            initials = parts[0].substring(0, 1).toUpperCase();
            if (parts.length > 1) initials += parts[1].substring(0, 1).toUpperCase();
        } else {
            initials = "W";
        }
        binding.tvAvatar.setText(initials);
        binding.tvProfileName.setText(name != null ? name : "Worker");
        binding.tvProfileWorkerId.setText(workerId != null ? workerId : "—");
        binding.tvProfileEmail.setText("📧 " + (email != null ? email : "—"));
        binding.tvProfileMobile.setText("📞 " + (mobile != null && !mobile.isEmpty() ? mobile : "—"));
        String area = prefs.getWorkerArea();
        binding.tvProfileArea.setText("📍 Area: " + (area != null && !area.isEmpty() ? area : "—"));
        binding.tvProfileSpec.setText("🔧 Specialization: " + prefs.getWorkerTypeDisplayLabel());

        // Presence status badge — if this screen is visible, heartbeats are running → ONLINE
        if (binding.tvPresenceStatus != null) {
            binding.tvPresenceStatus.setText("🟢 Online");
        }

        // Logout — delegates to WorkerActivity.logout() which:
        //   1. Stops heartbeat
        //   2. Calls POST /auth/worker-logout to set OFFLINE on backend
        //   3. Clears token and navigates to AuthActivity
        boolean dark = ThemeStore.isDark(requireContext());
        binding.tvThemeMode.setText(dark ? "Dark mode" : "White mode");
        binding.switchDark.setChecked(dark);
        binding.switchDark.setOnCheckedChangeListener((button, checked) -> {
            if (checked == ThemeStore.isDark(requireContext())) return;
            binding.tvThemeMode.setText(checked ? "Dark mode" : "White mode");
            ThemeStore.setDark(requireContext(), checked);
        });

        binding.btnLogout.setOnClickListener(x -> {
            if (getActivity() instanceof WorkerActivity) {
                ((WorkerActivity) getActivity()).logout();
            }
        });
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
