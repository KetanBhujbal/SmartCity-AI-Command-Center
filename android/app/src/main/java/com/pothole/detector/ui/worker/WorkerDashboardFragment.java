package com.pothole.detector.ui.worker;

import android.content.Intent;
import android.os.Bundle;
import android.provider.Settings;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.data.WorkerLocationManager;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.AssignmentResponse;
import com.pothole.detector.data.api.PresenceMeResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentWorkerDashboardBinding;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.Calendar;
import java.util.List;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Worker home screen — shows greeting, specialization, GPS disclosure, job counts, presence, and navigation.
 */
@AndroidEntryPoint
public class WorkerDashboardFragment extends Fragment {

    @Inject ApiService apiService;
    @Inject WorkerLocationManager workerLocationManager;
    private FragmentWorkerDashboardBinding binding;
    private AuthPrefs prefs;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentWorkerDashboardBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        prefs = new AuthPrefs(requireContext());

        // Greeting
        binding.tvGreeting.setText(getGreeting() + " 👷");
        binding.tvWorkerName.setText(prefs.getName());
        String workerId = prefs.getWorkerIdStr();
        binding.tvArea.setText("Worker ID: " + workerId);
        renderSpecializationBadge();

        // Presence status — show 🟢 Online while app is in foreground (heartbeat running)
        if (binding.tvPresenceStatus != null) {
            binding.tvPresenceStatus.setText("🟢 Online");
        }

        workerLocationManager.getLocationState().observe(getViewLifecycleOwner(), state -> {
            if (binding == null || state == null) return;
            binding.tvGpsTrackingStatus.setText("📍 " + state.message);
            boolean needsAction = state.status == WorkerLocationManager.Status.PERMISSION_DENIED
                    || state.status == WorkerLocationManager.Status.GPS_DISABLED;
            binding.btnEnableGps.setVisibility(needsAction ? View.VISIBLE : View.GONE);
            binding.btnEnableGps.setOnClickListener(x -> {
                if (state.status == WorkerLocationManager.Status.GPS_DISABLED) {
                    startActivity(new Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS));
                } else if (getActivity() instanceof WorkerActivity) {
                    ((WorkerActivity) getActivity()).requestWorkerPermissionsIfNeeded();
                }
            });
        });

        // Navigate to jobs
        binding.btnViewJobs.setOnClickListener(view ->
                Navigation.findNavController(v).navigate(R.id.action_dashboard_to_jobs));

        // Navigate to SmartCity AI Assistant
        binding.btnWorkerChatbot.setOnClickListener(view ->
                Navigation.findNavController(v).navigate(R.id.action_dashboard_to_chatbot));

        // Load assignment counts
        loadCounts();

        // Fetch real-time presence/availability from backend (refreshes availability)
        fetchPresenceStatus();
    }

    private void loadCounts() {
        String token = "Bearer " + prefs.getToken();
        apiService.getMyAssignments(token).enqueue(new Callback<List<AssignmentResponse>>() {
            @Override
            public void onResponse(@NonNull Call<List<AssignmentResponse>> call,
                                   @NonNull Response<List<AssignmentResponse>> response) {
                if (!isAdded() || binding == null) return;
                if (response.isSuccessful() && response.body() != null) {
                    List<AssignmentResponse> jobs = response.body();
                    int assigned   = 0, inProgress = 0, completed = 0;
                    for (AssignmentResponse a : jobs) {
                        if ("assigned".equals(a.status))               assigned++;
                        else if ("in_progress".equals(a.status))       inProgress++;
                        else if ("completed_by_worker".equals(a.status)) completed++;
                    }
                    binding.tvCountAssigned.setText(String.valueOf(assigned));
                    binding.tvCountInProgress.setText(String.valueOf(inProgress));
                    binding.tvCountCompleted.setText(String.valueOf(completed));
                } else {
                    binding.tvCountAssigned.setText("—");
                    binding.tvCountInProgress.setText("—");
                    binding.tvCountCompleted.setText("—");
                }
            }

            @Override
            public void onFailure(@NonNull Call<List<AssignmentResponse>> call, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.tvCountAssigned.setText("?");
                binding.tvCountInProgress.setText("?");
                binding.tvCountCompleted.setText("?");
            }
        });
    }

    /**
     * Fetches real-time presence and availability status from the backend.
     * Updates the availability badge (Available/Busy) from server-side state.
     */
    private void fetchPresenceStatus() {
        String token = "Bearer " + prefs.getToken();
        apiService.presenceMe(token).enqueue(new Callback<PresenceMeResponse>() {
            @Override
            public void onResponse(@NonNull Call<PresenceMeResponse> call,
                                   @NonNull Response<PresenceMeResponse> response) {
                if (!isAdded() || binding == null) return;
                if (response.isSuccessful() && response.body() != null) {
                    PresenceMeResponse me = response.body();
                    requireActivity().runOnUiThread(() -> {
                        // Presence indicator (should always be online if we're running)
                        if (binding.tvPresenceStatus != null) {
                            boolean isOnline = "online".equalsIgnoreCase(me.presenceStatus);
                            binding.tvPresenceStatus.setText(isOnline ? "🟢 Online" : "⚫ Offline");
                        }
                        // Availability badge (workers only)
                        if (binding.tvAvailabilityStatus != null && me.availabilityStatus != null) {
                            switch (me.availabilityStatus.toLowerCase()) {
                                case "available":
                                    binding.tvAvailabilityStatus.setText("✅ Available");
                                    break;
                                case "busy":
                                    binding.tvAvailabilityStatus.setText("🔴 Busy");
                                    break;
                                default:
                                    binding.tvAvailabilityStatus.setText("⚫ " + me.availabilityStatus);
                            }
                        }
                    });
                }
            }

            @Override
            public void onFailure(@NonNull Call<PresenceMeResponse> call, @NonNull Throwable t) {
                // Non-fatal — presence badge stays at default "🟢 Online"
            }
        });
    }

    private String getGreeting() {
        int hour = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        if (hour < 12) return "Good morning";
        if (hour < 17) return "Good afternoon";
        return "Good evening";
    }

    @Override
    public void onResume() {
        super.onResume();
        if (prefs != null && binding != null) {
            renderSpecializationBadge();
            workerLocationManager.refreshTracking();
        }
    }

    private void renderSpecializationBadge() {
        String wType = prefs.getWorkerType();
        String label = prefs.getWorkerTypeDisplayLabel();
        if ("POTHOLE".equalsIgnoreCase(wType)) {
            binding.tvWorkerSpecialization.setText("🛣️ " + label);
        } else if ("WASTE".equalsIgnoreCase(wType)) {
            binding.tvWorkerSpecialization.setText("♻️ " + label);
        } else {
            binding.tvWorkerSpecialization.setText("⚠️ " + label);
        }
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
