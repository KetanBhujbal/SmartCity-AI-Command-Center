package com.pothole.detector.ui.fragments;

import android.Manifest;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.app.ActivityCompat;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.NavController;
import androidx.navigation.Navigation;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;
import com.google.android.gms.tasks.CancellationTokenSource;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentDetectBinding;
import com.pothole.detector.data.detector.DetectionResult;
import com.pothole.detector.ui.DetectionViewModel;
import dagger.hilt.android.AndroidEntryPoint;
import java.io.InputStream;

@AndroidEntryPoint
public class DetectFragment extends Fragment {
    private FragmentDetectBinding binding;
    private DetectionViewModel vm;
    private boolean forwarded;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentDetectBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        vm = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        forwarded = false;

        vm.loading.observe(getViewLifecycleOwner(), loading -> {
            if (binding == null || loading == null) return;
            binding.progressBar.setVisibility(loading ? View.VISIBLE : View.GONE);
            binding.tvStatus.setText(loading ? "Analyzing image…" : "Complete");
        });

        vm.result.observe(getViewLifecycleOwner(), this::onDetectionReady);

        Uri uri = vm.getImageUri();
        if (uri == null) {
            binding.tvStatus.setText("No image selected");
            return;
        }

        // If we already have a result for this capture, go to Result once —
        // do not leave Detect on the back stack (that made Back bounce here).
        DetectionResult existing = vm.result.getValue();
        if (existing != null && !Boolean.TRUE.equals(vm.loading.getValue())) {
            goToResult(v);
            return;
        }

        // ── STEP 1: Get location, THEN load image and run detection ──────────
        binding.tvStatus.setText("Getting location…");
        fetchLocationThenDetect(uri);
    }

    // -------------------------------------------------------------------------
    // Location → Detection pipeline
    // -------------------------------------------------------------------------

    /**
     * Fetches the current GPS fix using FusedLocationProviderClient.
     * Detection only starts after location resolves (or fails gracefully).
     */
    private void fetchLocationThenDetect(Uri imageUri) {
        boolean fineOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        boolean coarseOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;

        if (!fineOk && !coarseOk) {
            // No location permission — proceed without location
            vm.setLocation(0.0, 0.0);
            loadAndDetect(imageUri);
            return;
        }

        FusedLocationProviderClient fusedClient =
                LocationServices.getFusedLocationProviderClient(requireActivity());

        // Request a fresh, high-accuracy single fix
        CancellationTokenSource cts = new CancellationTokenSource();
        fusedClient.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.getToken())
                .addOnSuccessListener(location -> {
                    if (location != null) {
                        vm.setLocation(location.getLatitude(), location.getLongitude());
                    } else {
                        // Fall back to last-known location
                        fusedClient.getLastLocation()
                                .addOnSuccessListener(last -> {
                                    if (last != null) {
                                        vm.setLocation(last.getLatitude(), last.getLongitude());
                                    } else {
                                        vm.setLocation(0.0, 0.0);
                                    }
                                    loadAndDetect(imageUri);
                                })
                                .addOnFailureListener(e -> {
                                    vm.setLocation(0.0, 0.0);
                                    loadAndDetect(imageUri);
                                });
                        return; // loadAndDetect called inside fallback callbacks
                    }
                    loadAndDetect(imageUri);
                })
                .addOnFailureListener(e -> {
                    vm.setLocation(0.0, 0.0);
                    loadAndDetect(imageUri);
                });
    }

    /**
     * Loads the bitmap from the captured URI and starts TFLite detection.
     * Called only after location has been set in the ViewModel.
     */
    private void loadAndDetect(Uri uri) {
        if (binding == null || !isAdded()) return;
        binding.tvStatus.setText("Analyzing image…");
        try {
            InputStream is = requireContext().getContentResolver().openInputStream(uri);
            Bitmap bmp = BitmapFactory.decodeStream(is);
            if (is != null) is.close();
            if (bmp == null) {
                binding.tvStatus.setText("Could not load the image");
                return;
            }
            vm.runDetection(bmp);
        } catch (Exception e) {
            binding.tvStatus.setText("Error loading image: " + e.getMessage());
        }
    }

    // -------------------------------------------------------------------------

    private void onDetectionReady(DetectionResult result) {
        if (result == null || binding == null) return;
        goToResult(requireView());
    }

    private void goToResult(View v) {
        if (forwarded || !isAdded()) return;
        NavController nav = Navigation.findNavController(v);
        if (nav.getCurrentDestination() == null
                || nav.getCurrentDestination().getId() != R.id.nav_detect) {
            return;
        }
        forwarded = true;
        nav.navigate(R.id.action_detect_to_result);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}