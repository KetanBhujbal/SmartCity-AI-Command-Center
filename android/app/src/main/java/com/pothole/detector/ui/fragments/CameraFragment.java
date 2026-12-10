package com.pothole.detector.ui.fragments;

import android.Manifest;
import android.content.ContentValues;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.*;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.camera.core.*;
import androidx.camera.lifecycle.ProcessCameraProvider;
import androidx.core.app.ActivityCompat;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;
import com.google.android.gms.tasks.CancellationTokenSource;
import com.google.common.util.concurrent.ListenableFuture;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentCameraBinding;
import com.pothole.detector.ui.DetectionViewModel;
import dagger.hilt.android.AndroidEntryPoint;
import pub.devrel.easypermissions.EasyPermissions;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@AndroidEntryPoint
public class CameraFragment extends Fragment implements EasyPermissions.PermissionCallbacks {
    private static final int RC_CAMERA   = 100;
    private static final int RC_LOCATION = 101;

    private FragmentCameraBinding binding;
    private DetectionViewModel vm;
    private ImageCapture imageCapture;
    private ExecutorService cameraExecutor;
    private FusedLocationProviderClient fusedClient;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentCameraBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        vm           = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        cameraExecutor = Executors.newSingleThreadExecutor();
        fusedClient  = LocationServices.getFusedLocationProviderClient(requireActivity());

        // ── Camera permission ────────────────────────────────────────────────
        if (EasyPermissions.hasPermissions(requireContext(), Manifest.permission.CAMERA)) {
            startCamera();
        } else {
            EasyPermissions.requestPermissions(this, "Camera permission needed",
                    RC_CAMERA, Manifest.permission.CAMERA);
        }

        // ── Buttons ──────────────────────────────────────────────────────────
        binding.btnCapture.setOnClickListener(x -> onCaptureClicked());
        binding.btnSwitch.setOnClickListener(x ->
                Toast.makeText(getContext(), "Rear camera only", Toast.LENGTH_SHORT).show());
        binding.btnClose.setOnClickListener(x ->
                Navigation.findNavController(v).popBackStack(R.id.nav_home, false));
    }

    // =========================================================================
    // Step 1 — User taps Capture → ask for location first
    // =========================================================================
    private void onCaptureClicked() {
        if (imageCapture == null) return;

        boolean fineOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        boolean coarseOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;

        if (!fineOk && !coarseOk) {
            // Request location permissions then re-trigger capture
            EasyPermissions.requestPermissions(this,
                    "Location permission is needed to tag potholes on the map",
                    RC_LOCATION,
                    Manifest.permission.ACCESS_FINE_LOCATION,
                    Manifest.permission.ACCESS_COARSE_LOCATION);
            return;
        }

        fetchLocationThenCapture();
    }

    // =========================================================================
    // Step 2 — Fetch GPS fix, THEN trigger camera shutter
    // =========================================================================
    private void fetchLocationThenCapture() {
        // Briefly disable the button to prevent double-taps while fetching location
        binding.btnCapture.setEnabled(false);
        Toast.makeText(getContext(), "Getting location…", Toast.LENGTH_SHORT).show();

        CancellationTokenSource cts = new CancellationTokenSource();

        fusedClient.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.getToken())
                .addOnSuccessListener(location -> {
                    if (!isAdded()) return;
                    if (location != null) {
                        // ✅ Got a fresh GPS fix
                        vm.setLocation(location.getLatitude(), location.getLongitude());
                        capturePhoto();
                    } else {
                        // Fallback: use last known location
                        fusedClient.getLastLocation()
                                .addOnSuccessListener(last -> {
                                    if (!isAdded()) return;
                                    if (last != null) {
                                        vm.setLocation(last.getLatitude(), last.getLongitude());
                                    } else {
                                        vm.setLocation(0.0, 0.0);
                                        Toast.makeText(getContext(),
                                                "⚠ Could not get location — continuing without GPS",
                                                Toast.LENGTH_SHORT).show();
                                    }
                                    capturePhoto();
                                })
                                .addOnFailureListener(e -> {
                                    if (!isAdded()) return;
                                    vm.setLocation(0.0, 0.0);
                                    capturePhoto();
                                });
                    }
                })
                .addOnFailureListener(e -> {
                    if (!isAdded()) return;
                    vm.setLocation(0.0, 0.0);
                    Toast.makeText(getContext(),
                            "⚠ Location failed — continuing without GPS",
                            Toast.LENGTH_SHORT).show();
                    capturePhoto();
                });
    }

    // =========================================================================
    // Step 3 — Take the photo (location already saved in ViewModel)
    // =========================================================================
    private void capturePhoto() {
        if (!isAdded() || imageCapture == null) {
            if (binding != null) binding.btnCapture.setEnabled(true);
            return;
        }

        ContentValues cv = new ContentValues();
        cv.put(MediaStore.MediaColumns.DISPLAY_NAME, "pothole_" + System.currentTimeMillis());
        cv.put(MediaStore.MediaColumns.MIME_TYPE, "image/jpeg");

        ImageCapture.OutputFileOptions opts = new ImageCapture.OutputFileOptions.Builder(
                requireContext().getContentResolver(),
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI, cv).build();

        imageCapture.takePicture(opts, cameraExecutor, new ImageCapture.OnImageSavedCallback() {
            @Override
            public void onImageSaved(@NonNull ImageCapture.OutputFileResults r) {
                Uri uri = r.getSavedUri();
                requireActivity().runOnUiThread(() -> {
                    if (binding != null) binding.btnCapture.setEnabled(true);
                    vm.setCapturedUri(uri);
                    if (!isAdded() || getView() == null) return;
                    Navigation.findNavController(requireView())
                            .navigate(R.id.action_camera_to_complaint_type);
                });
            }

            @Override
            public void onError(@NonNull ImageCaptureException e) {
                requireActivity().runOnUiThread(() -> {
                    if (binding != null) binding.btnCapture.setEnabled(true);
                    Toast.makeText(getContext(),
                            "Capture failed: " + e.getMessage(), Toast.LENGTH_SHORT).show();
                });
            }
        });
    }

    // =========================================================================
    // Camera setup
    // =========================================================================
    private void startCamera() {
        ListenableFuture<ProcessCameraProvider> future =
                ProcessCameraProvider.getInstance(requireContext());
        future.addListener(() -> {
            try {
                ProcessCameraProvider provider = future.get();
                Preview preview = new Preview.Builder().build();
                preview.setSurfaceProvider(binding.cameraPreview.getSurfaceProvider());

                imageCapture = new ImageCapture.Builder()
                        .setCaptureMode(ImageCapture.CAPTURE_MODE_MINIMIZE_LATENCY)
                        .build();

                provider.unbindAll();
                provider.bindToLifecycle(getViewLifecycleOwner(),
                        CameraSelector.DEFAULT_BACK_CAMERA, preview, imageCapture);
            } catch (ExecutionException | InterruptedException e) {
                Toast.makeText(getContext(), "Camera error: " + e.getMessage(), Toast.LENGTH_SHORT).show();
            }
        }, ContextCompat.getMainExecutor(requireContext()));
    }

    // =========================================================================
    // Permission callbacks
    // =========================================================================
    @Override
    public void onPermissionsGranted(int reqCode, @NonNull java.util.List<String> perms) {
        if (reqCode == RC_CAMERA)   startCamera();
        if (reqCode == RC_LOCATION) fetchLocationThenCapture(); // retry after permission granted
    }

    @Override
    public void onPermissionsDenied(int reqCode, @NonNull java.util.List<String> perms) {
        if (reqCode == RC_CAMERA) {
            Toast.makeText(getContext(), "Camera permission denied", Toast.LENGTH_SHORT).show();
        } else if (reqCode == RC_LOCATION) {
            // User denied location — capture photo without GPS tag
            Toast.makeText(getContext(), "Location denied — photo will have no GPS tag",
                    Toast.LENGTH_SHORT).show();
            vm.setLocation(0.0, 0.0);
            capturePhoto();
        }
    }

    @Override
    public void onRequestPermissionsResult(int rc, @NonNull String[] p, @NonNull int[] r) {
        super.onRequestPermissionsResult(rc, p, r);
        EasyPermissions.onRequestPermissionsResult(rc, p, r, this);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        if (cameraExecutor != null) cameraExecutor.shutdown();
        binding = null;
    }
}
