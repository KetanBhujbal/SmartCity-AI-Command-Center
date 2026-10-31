package com.pothole.detector.ui;

import android.content.Context;
import android.content.SharedPreferences;
import androidx.appcompat.app.AppCompatDelegate;

/** Remembers White or Dark and applies it before screens are drawn. */
public final class ThemeStore {
    private static final String PREFS = "pothole_theme";
    private static final String KEY_DARK = "dark";

    private ThemeStore() {}

    public static boolean isDark(Context context) {
        return prefs(context).getBoolean(KEY_DARK, false);
    }

    public static void apply(Context context) {
        AppCompatDelegate.setDefaultNightMode(
                isDark(context) ? AppCompatDelegate.MODE_NIGHT_YES : AppCompatDelegate.MODE_NIGHT_NO);
    }

    public static void setDark(Context context, boolean dark) {
        prefs(context).edit().putBoolean(KEY_DARK, dark).apply();
        apply(context);
    }

    private static SharedPreferences prefs(Context context) {
        return context.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }
}
