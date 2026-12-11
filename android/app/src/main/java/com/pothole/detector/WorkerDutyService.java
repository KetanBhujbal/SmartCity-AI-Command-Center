package com.pothole.detector;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;

import androidx.annotation.Nullable;
import androidx.core.app.NotificationCompat;

import com.pothole.detector.data.HeartbeatManager;
import com.pothole.detector.data.WorkerLocationManager;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.network.NotificationWebSocketClient;

import javax.inject.Inject;

import dagger.hilt.android.AndroidEntryPoint;

/**
 * Keeps the worker online and the notification socket open after the worker
 * switches to another app. Android drops a background socket, so an assignment
 * popup never arrived. This foreground service holds that connection.
 */
@AndroidEntryPoint
public class WorkerDutyService extends Service {

    private static final String TAG = "WorkerDuty";
    private static final String ONGOING_CHANNEL = "worker_duty";
    private static final int ONGOING_ID = 42;

    @Inject HeartbeatManager heartbeatManager;
    @Inject WorkerLocationManager workerLocationManager;

    private NotificationWebSocketClient socket;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        Notification ongoing = ongoingNotification();
        if (Build.VERSION.SDK_INT >= 34) {
            int fgType = ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC;
            if (workerLocationManager.hasLocationPermission()) {
                fgType |= ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION;
            }
            startForeground(ONGOING_ID, ongoing, fgType);
        } else {
            startForeground(ONGOING_ID, ongoing);
        }

        AuthPrefs prefs = new AuthPrefs(this);
        if (!prefs.isLoggedIn() || !prefs.isWorker() || prefs.getToken() == null) {
            workerLocationManager.stopTracking();
            stopSelf();
            return START_NOT_STICKY;
        }

        heartbeatManager.start();
        workerLocationManager.startTracking();
        if (socket == null) {
            socket = new NotificationWebSocketClient(this, prefs.getToken());
            socket.setListener((title, message, type) -> Log.i(TAG, "Assignment alert: " + title));
            socket.connect();
            Log.i(TAG, "Worker duty socket connected");
        }
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        if (socket != null) {
            socket.disconnect();
            socket = null;
        }
        heartbeatManager.stop();
        workerLocationManager.stopTracking();
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.N) {
            stopForeground(STOP_FOREGROUND_REMOVE);
        } else {
            stopForeground(true);
        }
        super.onDestroy();
    }

    @Nullable
    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    private Notification ongoingNotification() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            NotificationChannel channel = new NotificationChannel(
                    ONGOING_CHANNEL,
                    "Worker duty",
                    NotificationManager.IMPORTANCE_LOW
            );
            channel.setDescription("Keeps SmartCity assignment alerts connected while you use other apps");
            NotificationManager manager = getSystemService(NotificationManager.class);
            if (manager != null) manager.createNotificationChannel(channel);
        }
        return new NotificationCompat.Builder(this, ONGOING_CHANNEL)
                .setSmallIcon(R.drawable.ic_launcher_foreground)
                .setContentTitle("On duty")
                .setContentText(getString(R.string.worker_duty_content))
                .setOngoing(true)
                .setPriority(NotificationCompat.PRIORITY_LOW)
                .build();
    }
}
