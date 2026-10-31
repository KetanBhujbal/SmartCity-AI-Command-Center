package com.pothole.detector.ui;

import android.Manifest;
import android.content.Context;
import android.location.Location;
import android.util.Log;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;
import com.google.android.gms.tasks.CancellationTokenSource;
import dagger.hilt.android.lifecycle.HiltViewModel;
import dagger.hilt.android.qualifiers.ApplicationContext;
import javax.inject.Inject;

/**
 * Shared ViewModel that holds the GPS location for the current reporting session.
 *
 * The location is captured ONCE before the user accesses the camera/gallery.
 * It is then reused for the duplicate-check and the final submission.
 *
 * This ViewModel is activity-scoped so all fragments in the reporting flow
 * share the same GPS state.
 */
@HiltViewModel
public class LocationViewModel extends ViewModel {

    private static final String TAG = "LocationViewModel";

    private final Context ctx;

    /** Null = not yet obtained. Non-null = ready to use. */
    private final MutableLiveData<Location> _location = new MutableLiveData<>(null);
    public  final LiveData<Location>         location  = _location;

    /** True while an async location request is in flight. */
    private final MutableLiveData<Boolean> _loading = new MutableLiveData<>(false);
    public  final LiveData<Boolean>         loading  = _loading;

    /** Non-null when location permission was denied or GPS failed. */
    private final MutableLiveData<String> _error = new MutableLiveData<>(null);
    public  final LiveData<String>         error  = _error;

    @Inject
    public LocationViewModel(@ApplicationContext Context ctx) {
        this.ctx = ctx;
    }

    /** Returns true if a valid GPS fix has been obtained for this session. */
    public boolean isLocationReady() {
        return _location.getValue() != null;
    }

    /** Returns current latitude, or 0.0 if not yet obtained. */
    public double getLatitude() {
        Location loc = _location.getValue();
        return loc != null ? loc.getLatitude() : 0.0;
    }

    /** Returns current longitude, or 0.0 if not yet obtained. */
    public double getLongitude() {
        Location loc = _location.getValue();
        return loc != null ? loc.getLongitude() : 0.0;
    }

    /**
     * Request a fresh one-shot GPS fix.
     *
     * Must be called from a context that already HAS location permission
     * (check with EasyPermissions or ActivityCompat before calling).
     *
     * Emits:
     *   loading = true  → in progress
     *   location = …    → success (loading resets to false)
     *   error = "…"     → failure (loading resets to false)
     */
    @SuppressWarnings("MissingPermission")
    public void requestLocation() {
        _loading.setValue(true);
        _error.setValue(null);

        try {
            FusedLocationProviderClient client =
                    LocationServices.getFusedLocationProviderClient(ctx);
            CancellationTokenSource cts = new CancellationTokenSource();

            client.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.getToken())
                    .addOnSuccessListener(loc -> {
                        _loading.postValue(false);
                        if (loc != null) {
                            _location.postValue(loc);
                        } else {
                            _error.postValue("GPS returned no fix. Try again outdoors.");
                        }
                    })
                    .addOnFailureListener(e -> {
                        _loading.postValue(false);
                        _error.postValue("GPS error: " + e.getMessage());
                        Log.w(TAG, "Location request failed", e);
                    });
        } catch (SecurityException e) {
            _loading.postValue(false);
            _error.postValue("Location permission not granted.");
            Log.w(TAG, "Security exception — missing permission", e);
        }
    }

    /**
     * Directly store a GPS fix obtained externally (e.g. from HomeFragment / CameraFragment).
     * Marks location as ready so ResultFragment can submit without another fetch.
     */
    public void setLocation(double lat, double lng) {
        android.location.Location loc = new android.location.Location("fused");
        loc.setLatitude(lat);
        loc.setLongitude(lng);
        _location.setValue(loc);
        _error.setValue(null);
        _loading.setValue(false);
    }

    /** Called when starting a fresh reporting session — clears the cached location. */
    public void resetLocation() {
        _location.setValue(null);
        _error.setValue(null);
        _loading.setValue(false);
    }
}
