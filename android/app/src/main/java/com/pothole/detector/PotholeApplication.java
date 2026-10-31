package com.pothole.detector;

import android.app.Application;
import com.pothole.detector.ui.ThemeStore;
import dagger.hilt.android.HiltAndroidApp;

@HiltAndroidApp
public class PotholeApplication extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        ThemeStore.apply(this);
    }
}
