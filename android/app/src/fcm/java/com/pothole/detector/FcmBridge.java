package com.pothole.detector;

import android.content.Context;

import com.google.firebase.messaging.FirebaseMessaging;
import com.pothole.detector.data.local.AuthPrefs;

/** Compiled only when android/app/google-services.json is present. */
public final class FcmBridge {
    private FcmBridge() {}

    public static void fetchAndRegister(Context context, String jwt, String appType) {
        FirebaseMessaging.getInstance().getToken().addOnSuccessListener(token -> {
            if (token == null || token.isEmpty()) return;
            new AuthPrefs(context).saveFcmToken(token);
            PotholeFirebaseMessagingService.registerTokenWithBackend(context, jwt, token, appType);
        });
    }
}
