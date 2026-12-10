package com.pothole.detector;

import android.util.Log;

import androidx.annotation.NonNull;

import com.google.firebase.messaging.FirebaseMessagingService;
import com.google.firebase.messaging.RemoteMessage;
import com.pothole.detector.data.local.AuthPrefs;

import java.util.HashMap;
import java.util.Map;

/**
 * Receives FCM messages in the foreground, background, and after the process
 * was stopped. Display is handled here so the tap opens the right screen.
 */
public class FcmMessagingService extends FirebaseMessagingService {
    @Override
    public void onNewToken(@NonNull String token) {
        AuthPrefs prefs = new AuthPrefs(this);
        prefs.saveFcmToken(token);
        String jwt = prefs.getToken();
        if (jwt == null || jwt.isEmpty()) return;
        String appType = prefs.isWorker() ? "worker" : "user";
        PotholeFirebaseMessagingService.registerTokenWithBackend(this, jwt, token, appType);
    }

    @Override
    public void onMessageReceived(@NonNull RemoteMessage message) {
        Map<String, String> data = new HashMap<>(message.getData());
        String title = data.get("title");
        String body = data.get("body");
        if (message.getNotification() != null) {
            if (title == null) title = message.getNotification().getTitle();
            if (body == null) body = message.getNotification().getBody();
        }
        if (title == null) title = getString(R.string.notification_fallback_title);
        if (body == null) body = "Open the app to see this update.";
        Log.i("PotholeFCM", "Message received for " + data.get("notification_type"));
        PotholeFirebaseMessagingService.showLocalNotification(this, title, body, data);
    }
}
