package com.pothole.detector.data.api;

import android.content.Context;
import android.content.SharedPreferences;
import com.pothole.detector.BuildConfig;
import dagger.hilt.android.qualifiers.ApplicationContext;
import javax.inject.Inject;
import javax.inject.Singleton;

/**
 * Manages the backend base URL stored in SharedPreferences.
 *
 * Build-time selection (android/gradle.properties or -PBACKEND_TARGET=...):
 *   Emulator: http://10.0.2.2:8000/     ← Android emulator → host loopback
 *   Physical: http://192.168.1.30:8000/ ← LAN IP of the PC running FastAPI
 *
 * The user can also change this from the Settings screen without rebuilding.
 */
@Singleton
public class ApiConfig {

    private static final String PREFS_NAME = "api_config";
    private static final String KEY_BASE_URL = "base_url";

    /** Emulator URL: routes 10.0.2.2 → host machine loopback */
    public static final String DEFAULT_URL_EMULATOR = BuildConfig.EMULATOR_BASE_URL;

    /** Physical device URL: PC Wi-Fi LAN IP */
    public static final String DEFAULT_URL_PHYSICAL = BuildConfig.PHYSICAL_BASE_URL;

    /** Selected build default (from BACKEND_TARGET in gradle.properties) */
    public static final String DEFAULT_URL = BuildConfig.BASE_URL;

    private final SharedPreferences prefs;

    @Inject
    public ApiConfig(@ApplicationContext Context ctx) {
        prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    /** Returns the currently configured base URL (always ends with /). */
    public String getBaseUrl() {
        String url = prefs.getString(KEY_BASE_URL, DEFAULT_URL);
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

    /** Reset to build default URL. */
    public void resetToDefault() {
        prefs.edit().remove(KEY_BASE_URL).apply();
    }

    public boolean isDefault() {
        return DEFAULT_URL.equals(getBaseUrl());
    }
}
