package com.pothole.detector.data.api;

import android.content.Context;
import android.content.SharedPreferences;
import dagger.hilt.android.qualifiers.ApplicationContext;
import javax.inject.Inject;
import javax.inject.Singleton;

/**
 * Manages the backend base URL stored in SharedPreferences.
 *
 * Default: http://10.0.2.2:8000/ ← Android emulator → host loopback
 * Physical: http://192.168.X.X:8000/ ← LAN IP of the PC running FastAPI
 *
 * The user can change this from the Settings screen without rebuilding.
 */
@Singleton
public class ApiConfig {

    private static final String PREFS_NAME = "api_config";
    private static final String KEY_BASE_URL = "base_url";

    /** Default: emulator routes 10.0.2.2 → host machine */
    public static final String DEFAULT_URL_EMULATOR = "http://10.105.110.107:8000/";

    private final SharedPreferences prefs;

    @Inject
    public ApiConfig(@ApplicationContext Context ctx) {
        prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    /** Returns the currently configured base URL (always ends with /). */
    public String getBaseUrl() {
        String url = prefs.getString(KEY_BASE_URL, DEFAULT_URL_EMULATOR);
        if (!url.endsWith("/"))
            url += "/";
        return url;
    }

    /** Persists a new base URL. Takes effect immediately on next request. */
    public void setBaseUrl(String url) {
        if (url == null || url.trim().isEmpty())
            return;
        if (!url.endsWith("/"))
            url += "/";
        prefs.edit().putString(KEY_BASE_URL, url).apply();
    }

    /** Reset to default emulator URL. */
    public void resetToDefault() {
        prefs.edit().remove(KEY_BASE_URL).apply();
    }

    public boolean isDefault() {
        return DEFAULT_URL_EMULATOR.equals(getBaseUrl());
    }
}
