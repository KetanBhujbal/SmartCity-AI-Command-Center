package com.pothole.detector;

import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.util.Log;

import androidx.annotation.NonNull;
import androidx.core.app.NotificationCompat;

import com.pothole.detector.data.api.ApiConfig;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.DeviceTokenRequest;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.ui.worker.WorkerActivity;

import java.util.Map;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;
import retrofit2.Retrofit;
import retrofit2.converter.gson.GsonConverterFactory;

/**
 * Shows a system notification and registers the device token with the API.
 * The Firebase service that receives FCM messages lives in src/fcm and is
 * compiled only after google-services.json is added.
 */
public class PotholeFirebaseMessagingService {

    private static final String TAG          = "PotholeFCM";
    public  static final String CHANNEL_ID   = "pothole_notifications";
    private static final String CHANNEL_NAME = "Pothole Alerts";
    private static final String CHANNEL_DESC = "Notifications for pothole complaints and repairs";

    // ── Show a local system notification ──────────────────────────────────────

    /**
     * Display an Android system notification.
     * Call this from the WebSocket message handler when a push arrives
     * while the app is in the foreground.
     *
     * @param context Application or activity context.
     * @param title   Notification title.
     * @param message Notification body text.
     * @param extras  Optional key→value extras (e.g. complaint_id) for deep-link.
     */
    public static void showLocalNotification(
            @NonNull Context context,
            @NonNull String  title,
            @NonNull String  message,
            Map<String, String> extras
    ) {
        createNotificationChannel(context);

        // Tapping opens MainActivity; extras enable future deep-link navigation
        AuthPrefs prefs = new AuthPrefs(context);
        Class<?> destination = prefs.isWorker() ? WorkerActivity.class : MainActivity.class;
        Intent intent = new Intent(context, destination);
        intent.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        if (extras != null) {
            for (Map.Entry<String, String> e : extras.entrySet()) {
                intent.putExtra(e.getKey(), e.getValue());
            }
        }

        int piFlags = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            piFlags |= PendingIntent.FLAG_IMMUTABLE;
        }
        PendingIntent pendingIntent = PendingIntent.getActivity(
                context, (int) System.currentTimeMillis(), intent, piFlags
        );

        NotificationCompat.Builder builder = new NotificationCompat.Builder(context, CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_launcher_foreground)
                .setContentTitle(title)
                .setContentText(message)
                .setStyle(new NotificationCompat.BigTextStyle().bigText(message))
                .setAutoCancel(true)
                .setPriority(NotificationCompat.PRIORITY_HIGH)
                .setDefaults(NotificationCompat.DEFAULT_ALL)
                .setContentIntent(pendingIntent);

        NotificationManager mgr =
                (NotificationManager) context.getSystemService(Context.NOTIFICATION_SERVICE);
        if (mgr != null) {
            int id = extras != null && extras.get("notification_id") != null
                    ? extras.get("notification_id").hashCode()
                    : (int) System.currentTimeMillis();
            mgr.notify(id, builder.build());
        }
    }

    // ── Register FCM token with backend ───────────────────────────────────────

    /**
     * Registers an FCM device token with the backend REST API.
     * Call this from MainActivity/WorkerActivity when a fresh token is available.
     *
     * @param jwt      Bearer JWT of the authenticated user or worker.
     * @param fcmToken The FCM token string.
     * @param appType  "user" or "worker".
     */
    public static void registerTokenWithBackend(
            @NonNull Context context,
            @NonNull String jwt,
            @NonNull String fcmToken,
            @NonNull String appType
    ) {
        try {
            String baseUrl = new ApiConfig(context).getBaseUrl();
            if (!baseUrl.endsWith("/")) baseUrl = baseUrl + "/";
            Retrofit retrofit = new Retrofit.Builder()
                    .baseUrl(baseUrl)
                    .addConverterFactory(GsonConverterFactory.create())
                    .build();

            ApiService api = retrofit.create(ApiService.class);
            DeviceTokenRequest request = new DeviceTokenRequest(fcmToken, "android", appType);

            api.registerDeviceToken("Bearer " + jwt, request)
               .enqueue(new Callback<Map<String, String>>() {
                   @Override
                   public void onResponse(@NonNull Call<Map<String, String>> call,
                                          @NonNull Response<Map<String, String>> response) {
                       Log.d(TAG, "Token registered with backend: HTTP " + response.code());
                   }
                   @Override
                   public void onFailure(@NonNull Call<Map<String, String>> call,
                                         @NonNull Throwable t) {
                       Log.w(TAG, "Token registration failed (non-fatal): " + t.getMessage());
                   }
               });
        } catch (Exception e) {
            Log.w(TAG, "registerTokenWithBackend failed: " + e.getMessage());
        }
    }

    // ── Create notification channel (Android 8+) ──────────────────────────────

    private static void createNotificationChannel(@NonNull Context context) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                    CHANNEL_ID, CHANNEL_NAME, NotificationManager.IMPORTANCE_HIGH
            );
            channel.setDescription(CHANNEL_DESC);
            NotificationManager mgr = context.getSystemService(NotificationManager.class);
            if (mgr != null) mgr.createNotificationChannel(channel);
        }
    }

    // Private constructor — utility class, do not instantiate
    private PotholeFirebaseMessagingService() {}
}
