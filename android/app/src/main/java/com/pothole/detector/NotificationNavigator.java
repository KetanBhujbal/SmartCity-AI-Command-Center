package com.pothole.detector;

import android.content.Intent;
import android.os.Bundle;

import androidx.navigation.NavController;

/** Opens the complaint or assignment carried by a notification tap. */
public final class NotificationNavigator {
    private NotificationNavigator() {}

    public static void open(NavController navController, Intent intent, boolean worker) {
        if (navController == null || intent == null) return;
        String complaintId = intent.getStringExtra("complaint_id");
        String assignmentId = intent.getStringExtra("assignment_id");
        try {
            if (worker && assignmentId != null && !assignmentId.isEmpty()) {
                Bundle args = new Bundle();
                args.putString("assignmentId", assignmentId);
                navController.navigate(R.id.nav_worker_job_detail, args);
            } else if (!worker && complaintId != null && !complaintId.isEmpty()) {
                Bundle args = new Bundle();
                args.putString("report_id", complaintId);
                args.putString("detectionId", complaintId);
                navController.navigate(R.id.nav_details, args);
            }
        } catch (Exception ignored) {
            // The destination is already showing, or the graph is not ready yet.
        }
        intent.removeExtra("complaint_id");
        intent.removeExtra("assignment_id");
    }
}
