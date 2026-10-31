package com.pothole.detector.ui.fragments;

import android.Manifest;
import android.location.Location;
import android.os.Bundle;
import android.view.*;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import com.google.android.gms.location.*;
import com.pothole.detector.databinding.FragmentLocationBinding;
import dagger.hilt.android.AndroidEntryPoint;
import pub.devrel.easypermissions.EasyPermissions;
import java.util.Locale;

@AndroidEntryPoint
public class LocationFragment extends Fragment implements EasyPermissions.PermissionCallbacks {
    private static final int RC_LOCATION = 200;
    private FragmentLocationBinding binding;
    private FusedLocationProviderClient fusedClient;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentLocationBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        fusedClient = LocationServices.getFusedLocationProviderClient(requireContext());

        binding.btnGetLocation.setOnClickListener(x -> requestLocation());
    }

    private void requestLocation() {
        String[] perms = {Manifest.permission.ACCESS_FINE_LOCATION,
                          Manifest.permission.ACCESS_COARSE_LOCATION};
        if (EasyPermissions.hasPermissions(requireContext(), perms)) {
            fetchLocation();
        } else {
            EasyPermissions.requestPermissions(this,
                    "Location permission needed for GPS coordinates",
                    RC_LOCATION, perms);
        }
    }

    @SuppressWarnings("MissingPermission")
    private void fetchLocation() {
        binding.tvStatus.setText("Getting GPS fix…");
        binding.progressLocation.setVisibility(View.VISIBLE);

        LocationRequest req = new LocationRequest.Builder(
                Priority.PRIORITY_HIGH_ACCURACY, 5000)
                .setMaxUpdates(1).build();

        fusedClient.requestLocationUpdates(req, new LocationCallback() {
            @Override
            public void onLocationResult(@NonNull LocationResult result) {
                fusedClient.removeLocationUpdates(this);
                Location loc = result.getLastLocation();
                if (loc != null) showLocation(loc);
            }
        }, requireActivity().getMainLooper());
    }

    private void showLocation(Location loc) {
        binding.progressLocation.setVisibility(View.GONE);
        binding.tvStatus.setText("Location acquired ✅");
        binding.tvLatitude.setText(String.format(Locale.US, "%.6f", loc.getLatitude()));
        binding.tvLongitude.setText(String.format(Locale.US, "%.6f", loc.getLongitude()));
        binding.tvAccuracy.setText(String.format(Locale.US, "%.1f m", loc.getAccuracy()));
        binding.tvProvider.setText(loc.getProvider());
    }

    @Override
    public void onPermissionsGranted(int rc, @NonNull java.util.List<String> p) { fetchLocation(); }
    @Override
    public void onPermissionsDenied(int rc, @NonNull java.util.List<String> p) {
        Toast.makeText(getContext(), "Location permission denied", Toast.LENGTH_SHORT).show();
    }
    @Override
    public void onRequestPermissionsResult(int rc, @NonNull String[] p, @NonNull int[] r) {
        super.onRequestPermissionsResult(rc, p, r);
        EasyPermissions.onRequestPermissionsResult(rc, p, r, this);
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
