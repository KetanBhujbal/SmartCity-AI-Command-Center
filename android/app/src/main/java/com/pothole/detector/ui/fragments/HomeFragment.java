package com.pothole.detector.ui.fragments;

import android.Manifest;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.view.*;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.app.ActivityCompat;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;
import com.google.android.gms.tasks.CancellationTokenSource;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentHomeBinding;
import com.pothole.detector.ui.DetectionViewModel;
import com.pothole.detector.ui.LocationViewModel;
import dagger.hilt.android.AndroidEntryPoint;

/**
 * Home screen — fetches GPS on load and shows it in the Location card.
 * Camera and Gallery are available after GPS is locked.
 */
@AndroidEntryPoint
public class HomeFragment extends Fragment {

    private FragmentHomeBinding binding;
    private DetectionViewModel vm;
    private LocationViewModel locationVm;
    private FusedLocationProviderClient fusedClient;

    private final ActivityResultLauncher<String[]> locationPermissionLauncher =
            registerForActivityResult(new ActivityResultContracts.RequestMultiplePermissions(),
                    granted -> {
                        boolean allowed = Boolean.TRUE.equals(granted.get(Manifest.permission.ACCESS_FINE_LOCATION))
                                || Boolean.TRUE.equals(granted.get(Manifest.permission.ACCESS_COARSE_LOCATION));
                        if (allowed) {
                            fetchAndDisplayLocation();
                        } else {
                            showLocationStatus("Location permission not granted", false);
                        }
                    });

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentHomeBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        vm          = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        locationVm  = new ViewModelProvider(requireActivity()).get(LocationViewModel.class);
        fusedClient = LocationServices.getFusedLocationProviderClient(requireActivity());

        // ── Navigation buttons ────────────────────────────────────────────────
        binding.btnCamera.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.action_home_to_camera));
        binding.btnGallery.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.action_home_to_gallery));
        binding.btnHistory.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.nav_history));
        binding.btnMap.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.nav_map));
        binding.btnTwoPhotoReport.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.action_home_to_two_view));
        binding.btnChatbot.setOnClickListener(x ->
                Navigation.findNavController(v).navigate(R.id.action_home_to_chatbot));
        binding.btnGetLocation.setOnClickListener(x -> requestLocation());

        // ── Fetch location on screen open ─────────────────────────────────────
        fetchAndDisplayLocation();
    }

    private void requestLocation() {
        boolean fineOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        boolean coarseOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        if (fineOk || coarseOk) {
            fetchAndDisplayLocation();
            return;
        }
        locationPermissionLauncher.launch(new String[]{
                Manifest.permission.ACCESS_FINE_LOCATION,
                Manifest.permission.ACCESS_COARSE_LOCATION
        });
    }

    // -------------------------------------------------------------------------
    // Location fetch
    // -------------------------------------------------------------------------
    private void fetchAndDisplayLocation() {
        boolean fineOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        boolean coarseOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;

        if (!fineOk && !coarseOk) {
            showLocationStatus("Location permission not granted", false);
            return;
        }

        showLocationStatus("Fetching location…", false);

        CancellationTokenSource cts = new CancellationTokenSource();
        fusedClient.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.getToken())
                .addOnSuccessListener(location -> {
                    if (!isAdded() || binding == null) return;
                    if (location != null) {
                        showCoordinates(location.getLatitude(), location.getLongitude());
                    } else {
                        // Fallback to last known
                        fusedClient.getLastLocation()
                                .addOnSuccessListener(last -> {
                                    if (!isAdded() || binding == null) return;
                                    if (last != null) {
                                        showCoordinates(last.getLatitude(), last.getLongitude());
                                    } else {
                                        showLocationStatus("Could not get location", false);
                                    }
                                })
                                .addOnFailureListener(e ->
                                        showLocationStatus("Location unavailable", false));
                    }
                })
                .addOnFailureListener(e -> {
                    if (!isAdded() || binding == null) return;
                    showLocationStatus("Location unavailable", false);
                });
    }

    /** Show "Location confirmed" + green lat/lng values */
    private void showCoordinates(double lat, double lng) {
        // Store in BOTH ViewModels so ResultFragment (which uses LocationViewModel) can submit
        vm.setLocation(lat, lng);
        locationVm.setLocation(lat, lng);

        binding.tvLocationStatus.setText("Location confirmed");
        binding.tvLocationStatus.setTextColor(
                androidx.core.content.ContextCompat.getColor(requireContext(),
                        com.pothole.detector.R.color.colorPrimary));
        binding.tvLatitude.setText(String.format("Latitude   %f", lat));
        binding.tvLongitude.setText(String.format("Longitude  %f", lng));
        binding.tvLatitude.setVisibility(View.VISIBLE);
        binding.tvLongitude.setVisibility(View.VISIBLE);
        binding.btnGetLocation.setText("Refresh location");
    }

    /** Show a plain status message without coordinates */
    private void showLocationStatus(String message, boolean isSuccess) {
        if (binding == null) return;
        binding.tvLocationStatus.setText(message);
        binding.tvLatitude.setVisibility(View.GONE);
        binding.tvLongitude.setVisibility(View.GONE);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}
