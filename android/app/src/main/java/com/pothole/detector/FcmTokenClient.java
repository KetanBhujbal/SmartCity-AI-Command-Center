package com.pothole.detector;

import android.content.Context;
import android.util.Log;

/**
 * Asks Firebase for a token when the FCM source set is compiled in.
 * Without google-services.json the bridge class is absent and push stays off.
 */
public final class FcmTokenClient {
    private FcmTokenClient() {}

    public static void fetchAndRegister(Context context, String jwt, String appType) {
        if (jwt == null || jwt.isEmpty()) return;
        try {
            Class<?> bridge = Class.forName("com.pothole.detector.FcmBridge");
            bridge.getMethod("fetchAndRegister", Context.class, String.class, String.class)
                    .invoke(null, context, jwt, appType);
        } catch (ClassNotFoundException e) {
            Log.i("PotholeFCM", "Push is off until google-services.json is added and the app is rebuilt.");
        } catch (Exception e) {
            Log.w("PotholeFCM", "Could not read the FCM token: " + e.getMessage());
        }
    }
}
