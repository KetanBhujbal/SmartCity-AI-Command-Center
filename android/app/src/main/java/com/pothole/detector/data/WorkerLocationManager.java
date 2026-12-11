package com.pothole.detector.data;

import android.Manifest;
import android.annotation.SuppressLint;
import android.content.Context;
import android.content.pm.PackageManager;
import android.location.Location;
import android.location.LocationManager;
import android.os.Looper;
import android.util.Log;
import androidx.annotation.NonNull;
import androidx.core.content.ContextCompat;
import androidx.core.location.LocationManagerCompat;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import com.google.android.gms.location.FusedLocationProviderClient;
import com.google.android.gms.location.LocationCallback;
import com.google.android.gms.location.LocationRequest;
import com.google.android.gms.location.LocationResult;
import com.google.android.gms.location.LocationServices;
import com.google.android.gms.location.Priority;
import com.google.android.gms.tasks.CancellationTokenSource;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.WorkerLocationRequest;
import com.pothole.detector.data.api.WorkerLocationResponse;
import com.pothole.detector.data.local.AuthPrefs;
import dagger.hilt.android.qualifiers.ApplicationContext;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import javax.inject.Inject;
import javax.inject.Singleton;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Manages authenticated worker GPS updates while on duty.
 * Only tracks when logged in with the worker role; never tracks citizens.
 */
@Singleton
public class WorkerLocationManager {

    private static final String TAG = "WorkerLocationMgr";

    /** Configurable initial worker GPS interval (30 seconds). */
    public static final long UPDATE_INTERVAL_MS = 30_000L;
    public static final long MIN_UPDATE_INTERVAL_MS = 15_000L;

    public enum Status {
        OFF_DUTY,
        PERMISSION_DENIED,
        GPS_DISABLED,
        SEARCHING,
        ACTIVE,
        UNAVAILABLE
    }

    public static class LocationState {
        public final Status status;
        public final String message;
        public final Double accuracyMeters;

        public LocationState(Status status, String message, Double accuracyMeters) {
            this.status = status;
            this.message = message;
            this.accuracyMeters = accuracyMeters;
        }
    }

    private final Context appContext;
    private final ApiService apiService;
    private final AuthPrefs authPrefs;
    private final FusedLocationProviderClient fusedClient;
    private final MutableLiveData<LocationState> stateLive = new MutableLiveData<>(
            new LocationState(Status.OFF_DUTY, "Location sharing paused (off duty)", null)
    );

    private LocationCallback locationCallback;
    private boolean isTracking = false;

    @Inject
    public WorkerLocationManager(
            @ApplicationContext Context context,
            ApiService apiService,
            AuthPrefs authPrefs
    ) {
        this.appContext = context.getApplicationContext();
        this.apiService = apiService;
        this.authPrefs = authPrefs;
        this.fusedClient = LocationServices.getFusedLocationProviderClient(this.appContext);
    }

    public LiveData<LocationState> getLocationState() {
        return stateLive;
    }

    public boolean hasLocationPermission() {
        return ContextCompat.checkSelfPermission(appContext, Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED
                || ContextCompat.checkSelfPermission(appContext, Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
    }

    public boolean isDeviceLocationEnabled() {
        LocationManager lm = (LocationManager) appContext.getSystemService(Context.LOCATION_SERVICE);
        return lm != null && LocationManagerCompat.isLocationEnabled(lm);
    }

    public static boolean isValidCoordinate(double lat, double lng) {
        if (!Double.isFinite(lat) || !Double.isFinite(lng)) return false;
        if (lat < -90.0 || lat > 90.0 || lng < -180.0 || lng > 180.0) return false;
        return !(lat == 0.0 && lng == 0.0);
    }

    @SuppressLint("MissingPermission")
    public synchronized void startTracking() {
        if (!authPrefs.isLoggedIn() || !authPrefs.isWorker() || authPrefs.getToken() == null) {
            stopTracking();
            return;
        }

        if (!hasLocationPermission()) {
            stateLive.postValue(new LocationState(
                    Status.PERMISSION_DENIED,
                    "Location permission required for nearby complaint assignment",
                    null
            ));
            return;
        }

        if (!isDeviceLocationEnabled()) {
            stateLive.postValue(new LocationState(
                    Status.GPS_DISABLED,
                    "GPS is disabled. Enable device location to receive nearby jobs",
                    null
            ));
            return;
        }

        if (isTracking) {
            return;
        }

        stateLive.postValue(new LocationState(
                Status.SEARCHING,
                "Acquiring live duty GPS…",
                null
        ));

        locationCallback = new LocationCallback() {
            @Override
            public void onLocationResult(@NonNull LocationResult result) {
                Location latest = result.getLastLocation();
                if (latest != null) {
                    handleLocation(latest);
                }
            }
        };

        LocationRequest request = new LocationRequest.Builder(
                Priority.PRIORITY_BALANCED_POWER_ACCURACY,
                UPDATE_INTERVAL_MS
        )
                .setMinUpdateIntervalMillis(MIN_UPDATE_INTERVAL_MS)
                .build();

        try {
            fusedClient.requestLocationUpdates(request, locationCallback, Looper.getMainLooper());
            isTracking = true;
            requestSingleFix();
        } catch (SecurityException se) {
            Log.w(TAG, "Location permission missing while starting updates");
            stateLive.postValue(new LocationState(
                    Status.PERMISSION_DENIED,
                    "Location permission denied",
                    null
            ));
        }
    }

    public synchronized void refreshTracking() {
        if (!authPrefs.isLoggedIn() || !authPrefs.isWorker()) {
            stopTracking();
            return;
        }
        if (isTracking && (!hasLocationPermission() || !isDeviceLocationEnabled())) {
            stopTracking();
        }
        startTracking();
    }

    @SuppressLint("MissingPermission")
    private void requestSingleFix() {
        if (!hasLocationPermission()) return;
        CancellationTokenSource cts = new CancellationTokenSource();
        fusedClient.getCurrentLocation(Priority.PRIORITY_HIGH_ACCURACY, cts.getToken())
                .addOnSuccessListener(loc -> {
                    if (loc != null) {
                        handleLocation(loc);
                    } else {
                        fusedClient.getLastLocation().addOnSuccessListener(last -> {
                            if (last != null) {
                                handleLocation(last);
                            } else {
                                stateLive.postValue(new LocationState(
                                        Status.UNAVAILABLE,
                                        "Waiting for GPS fix… ensure clear sky or emulator mock location",
                                        null
                                ));
                            }
                        });
                    }
                })
                .addOnFailureListener(e -> Log.d(TAG, "Single fix unavailable: " + e.getMessage()));
    }

    private void handleLocation(@NonNull Location location) {
        if (!authPrefs.isLoggedIn() || !authPrefs.isWorker()) {
            stopTracking();
            return;
        }
        String token = authPrefs.getToken();
        if (token == null || token.trim().isEmpty()) {
            stopTracking();
            return;
        }

        double lat = location.getLatitude();
        double lng = location.getLongitude();
        if (!isValidCoordinate(lat, lng)) {
            stateLive.postValue(new LocationState(
                    Status.UNAVAILABLE,
                    "Received invalid GPS reading; waiting for next fix",
                    null
            ));
            return;
        }

        Double accuracyM = location.hasAccuracy() ? (double) location.getAccuracy() : null;
        WorkerLocationRequest body = new WorkerLocationRequest(lat, lng, accuracyM);

        apiService.updateWorkerLocation("Bearer " + token, body).enqueue(new Callback<WorkerLocationResponse>() {
            @Override
            public void onResponse(
                    @NonNull Call<WorkerLocationResponse> call,
                    @NonNull Response<WorkerLocationResponse> response
            ) {
                if (response.isSuccessful()) {
                    String timeLabel = new SimpleDateFormat("HH:mm:ss", Locale.getDefault())
                            .format(new Date());
                    String accLabel = accuracyM != null
                            ? " · ±" + Math.round(accuracyM) + "m"
                            : "";
                    stateLive.postValue(new LocationState(
                            Status.ACTIVE,
                            "On-duty GPS active (updated " + timeLabel + accLabel + ")",
                            accuracyM
                    ));
                } else {
                    stateLive.postValue(new LocationState(
                            Status.UNAVAILABLE,
                            "GPS sync deferred (HTTP " + response.code() + ")",
                            accuracyM
                    ));
                }
            }

            @Override
            public void onFailure(@NonNull Call<WorkerLocationResponse> call, @NonNull Throwable t) {
                stateLive.postValue(new LocationState(
                        Status.UNAVAILABLE,
                        "GPS update waiting for network",
                        accuracyM
                ));
            }
        });
    }

    public synchronized void stopTracking() {
        if (locationCallback != null) {
            fusedClient.removeLocationUpdates(locationCallback);
            locationCallback = null;
        }
        isTracking = false;
        stateLive.postValue(new LocationState(
                Status.OFF_DUTY,
                "Location sharing stopped (off duty / signed out)",
                null
        ));
        Log.i(TAG, "Worker GPS tracking stopped");
    }
}
