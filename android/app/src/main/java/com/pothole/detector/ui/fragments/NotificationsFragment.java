package com.pothole.detector.ui.fragments;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.ProgressBar;
import android.widget.Toast;

import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;

import com.google.android.material.dialog.MaterialAlertDialogBuilder;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.NotificationResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.ui.notifications.NotificationAdapter;
import dagger.hilt.android.AndroidEntryPoint;

import java.util.ArrayList;
import java.util.List;
import java.util.Map;

import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Displays the authenticated user's notifications.
 * - Fetches from GET /api/v1/notifications/
 * - Clicking a notification marks it as read and navigates to the complaint
 * - Long press offers delete option
 * - "Mark all read" button batch-reads everything
 */
@AndroidEntryPoint
public class NotificationsFragment extends Fragment
        implements NotificationAdapter.OnNotificationClickListener {

    private RecyclerView        rvNotifications;
    private ProgressBar         progressBar;
    private View                layoutEmpty;
    private NotificationAdapter adapter;
    private final List<NotificationResponse> items = new ArrayList<>();

    @javax.inject.Inject ApiService  api;
    private AuthPrefs   prefs;
    private String      bearerToken;

    @Nullable
    @Override
    public View onCreateView(@NonNull LayoutInflater inflater,
                             @Nullable ViewGroup container,
                             @Nullable Bundle savedInstanceState) {
        return inflater.inflate(R.layout.fragment_notifications, container, false);
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);

        rvNotifications = view.findViewById(R.id.rvNotifications);
        progressBar     = view.findViewById(R.id.progressBarNotifications);
        layoutEmpty     = view.findViewById(R.id.layoutEmptyNotifications);
        Button btnMarkAll = view.findViewById(R.id.btnMarkAllRead);

        prefs       = new AuthPrefs(requireContext());
        // api is injected by Hilt
        bearerToken = "Bearer " + prefs.getToken();

        adapter = new NotificationAdapter(items, this);
        rvNotifications.setLayoutManager(new LinearLayoutManager(requireContext()));
        rvNotifications.setAdapter(adapter);

        btnMarkAll.setOnClickListener(v -> markAllRead());

        loadNotifications();
    }

    @Override
    public void onResume() {
        super.onResume();
        loadNotifications();
    }

    // ── Load ──────────────────────────────────────────────────────────────────

    private void loadNotifications() {
        progressBar.setVisibility(View.VISIBLE);
        layoutEmpty.setVisibility(View.GONE);

        api.getNotifications(bearerToken, 0, 100, false)
           .enqueue(new Callback<List<NotificationResponse>>() {
               @Override
               public void onResponse(@NonNull Call<List<NotificationResponse>> call,
                                      @NonNull Response<List<NotificationResponse>> response) {
                   progressBar.setVisibility(View.GONE);
                   if (!isAdded()) return;
                   if (response.isSuccessful() && response.body() != null) {
                       items.clear();
                       items.addAll(response.body());
                       adapter.notifyDataSetChanged();
                       updateEmptyState();
                   }
               }

               @Override
               public void onFailure(@NonNull Call<List<NotificationResponse>> call,
                                     @NonNull Throwable t) {
                   progressBar.setVisibility(View.GONE);
                   if (isAdded()) {
                       Toast.makeText(requireContext(),
                               "Failed to load notifications", Toast.LENGTH_SHORT).show();
                   }
               }
           });
    }

    // ── Mark one as read ──────────────────────────────────────────────────────

    @Override
    public void onNotificationClick(NotificationResponse notification) {
        if (!notification.isRead) {
            api.markNotificationRead(bearerToken, notification.id)
               .enqueue(new Callback<NotificationResponse>() {
                   @Override
                   public void onResponse(@NonNull Call<NotificationResponse> call,
                                          @NonNull Response<NotificationResponse> response) {
                       if (response.isSuccessful()) {
                           adapter.markRead(notification.id);
                           // Update badge count in activity
                           if (getActivity() instanceof com.pothole.detector.MainActivity) {
                               ((com.pothole.detector.MainActivity) getActivity())
                                       .decrementNotificationBadge();
                           }
                       }
                   }
                   @Override
                   public void onFailure(@NonNull Call<NotificationResponse> call,
                                         @NonNull Throwable t) { /* silent */ }
               });
        }

        // Navigate to complaint if we have a complaint_id
        if (notification.complaintId != null && !notification.complaintId.isEmpty()) {
            // Navigate to DetailsFragment with the complaint ID
            Bundle args = new Bundle();
            args.putString("report_id", notification.complaintId);
            args.putString("detectionId", notification.complaintId);
            try {
                androidx.navigation.Navigation.findNavController(requireView())
                        .navigate(R.id.nav_details, args);
            } catch (Exception ignored) { /* may not be navigable from this context */ }
        }
    }

    @Override
    public void onNotificationLongClick(NotificationResponse notification) {
        new MaterialAlertDialogBuilder(requireContext())
                .setTitle("Delete notification?")
                .setMessage("\"" + notification.title + "\"")
                .setPositiveButton("Delete", (d, w) -> deleteNotification(notification))
                .setNegativeButton("Cancel", null)
                .show();
    }

    // ── Mark all read ─────────────────────────────────────────────────────────

    private void markAllRead() {
        api.markAllNotificationsRead(bearerToken)
           .enqueue(new Callback<Map<String, Object>>() {
               @Override
               public void onResponse(@NonNull Call<Map<String, Object>> call,
                                      @NonNull Response<Map<String, Object>> response) {
                   if (response.isSuccessful() && isAdded()) {
                       adapter.markAllRead();
                       if (getActivity() instanceof com.pothole.detector.MainActivity) {
                           ((com.pothole.detector.MainActivity) getActivity())
                                   .clearNotificationBadge();
                       }
                       Toast.makeText(requireContext(), "All notifications marked as read",
                               Toast.LENGTH_SHORT).show();
                   }
               }
               @Override
               public void onFailure(@NonNull Call<Map<String, Object>> call,
                                     @NonNull Throwable t) { /* silent */ }
           });
    }

    // ── Delete ────────────────────────────────────────────────────────────────

    private void deleteNotification(NotificationResponse notification) {
        api.deleteNotification(bearerToken, notification.id)
           .enqueue(new Callback<Void>() {
               @Override
               public void onResponse(@NonNull Call<Void> call,
                                      @NonNull Response<Void> response) {
                   if (response.isSuccessful() && isAdded()) {
                       adapter.remove(notification.id);
                       updateEmptyState();
                   }
               }
               @Override
               public void onFailure(@NonNull Call<Void> call, @NonNull Throwable t) { /* silent */ }
           });
    }

    // ── Helpers ───────────────────────────────────────────────────────────────

    private void updateEmptyState() {
        boolean empty = items.isEmpty();
        layoutEmpty.setVisibility(empty ? View.VISIBLE : View.GONE);
        rvNotifications.setVisibility(empty ? View.GONE : View.VISIBLE);
    }
}
