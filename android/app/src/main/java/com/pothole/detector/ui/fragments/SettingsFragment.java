package com.pothole.detector.ui.fragments;

import android.os.Bundle;
import android.view.*;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import com.pothole.detector.ui.ThemeStore;
import com.pothole.detector.data.api.ApiConfig;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.HealthResponse;
import com.pothole.detector.databinding.FragmentSettingsBinding;
import dagger.hilt.android.AndroidEntryPoint;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;
import javax.inject.Inject;

/**
 * Settings screen — lets the user configure the backend URL for
 * emulator vs. physical device without rebuilding the APK.
 *
 * Emulator default:  http://10.0.2.2:8000/
 * Physical device:   http://192.168.X.X:8000/   (LAN IP of the PC)
 */
@AndroidEntryPoint
public class SettingsFragment extends Fragment {

    @Inject ApiConfig  apiConfig;
    @Inject ApiService apiService;

    private FragmentSettingsBinding binding;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentSettingsBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        boolean dark = ThemeStore.isDark(requireContext());
        binding.tvThemeMode.setText(dark ? "Dark mode" : "White mode");
        binding.switchDark.setChecked(dark);
        binding.switchDark.setOnCheckedChangeListener((button, checked) -> {
            if (checked == ThemeStore.isDark(requireContext())) return;
            binding.tvThemeMode.setText(checked ? "Dark mode" : "White mode");
            ThemeStore.setDark(requireContext(), checked);
        });

        // Show current URL
        binding.etBaseUrl.setText(apiConfig.getBaseUrl());

        // Save button
        binding.btnSave.setOnClickListener(__ -> {
            String url = binding.etBaseUrl.getText().toString().trim();
            if (url.isEmpty()) {
                binding.etBaseUrl.setError("URL cannot be empty");
                return;
            }
            if (!url.startsWith("http")) {
                binding.etBaseUrl.setError("URL must start with http:// or https://");
                return;
            }
            apiConfig.setBaseUrl(url);
            Toast.makeText(getContext(), "✓ Saved. Testing connection…", Toast.LENGTH_SHORT).show();
            testConnection();
        });

        // Reset to default button
        binding.btnReset.setOnClickListener(__ -> {
            apiConfig.resetToDefault();
            binding.etBaseUrl.setText(apiConfig.getBaseUrl());
            binding.tvConnectionStatus.setText("Reset to default: " + apiConfig.getBaseUrl());
        });

        // Test connection button
        binding.btnTest.setOnClickListener(__ -> testConnection());

        // Hint labels
        binding.tvHintEmulator.setText("Emulator:  http://10.0.2.2:8000/");
        binding.tvHintDevice.setText(
                "Physical device:  http://<LAN-IP>:8000/\n" +
                "(find your IP: run  ipconfig  on the PC running FastAPI)");
    }

    private void testConnection() {
        binding.tvConnectionStatus.setText("Testing…");
        binding.tvConnectionStatus.setTextColor(0xFF8899BB);

        apiService.healthCheck().enqueue(new Callback<HealthResponse>() {
            @Override
            public void onResponse(@NonNull Call<HealthResponse> c,
                                   @NonNull Response<HealthResponse> r) {
                if (!isAdded()) return;
                requireActivity().runOnUiThread(() -> {
                    if (r.isSuccessful() && r.body() != null) {
                        String msg = "✓ Connected  —  v" + r.body().version +
                                " (" + r.body().env + ")";
                        binding.tvConnectionStatus.setText(msg);
                        binding.tvConnectionStatus.setTextColor(0xFF22C55E);
                    } else {
                        binding.tvConnectionStatus.setText(
                                "✗ Server returned " + r.code());
                        binding.tvConnectionStatus.setTextColor(0xFFEF4444);
                    }
                });
            }
            @Override
            public void onFailure(@NonNull Call<HealthResponse> c, @NonNull Throwable t) {
                if (!isAdded()) return;
                requireActivity().runOnUiThread(() -> {
                    binding.tvConnectionStatus.setText("✗ " + t.getMessage());
                    binding.tvConnectionStatus.setTextColor(0xFFEF4444);
                });
            }
        });
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
