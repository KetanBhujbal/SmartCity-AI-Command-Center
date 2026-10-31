package com.pothole.detector.ui.notifications;

import android.content.Context;
import android.graphics.Typeface;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.ImageView;
import android.widget.TextView;

import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;

import com.pothole.detector.R;
import com.pothole.detector.data.api.NotificationResponse;

import java.text.ParseException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.TimeZone;

/**
 * RecyclerView adapter for the notification list.
 * Unread notifications are displayed with bold text and a colored accent dot.
 */
public class NotificationAdapter extends RecyclerView.Adapter<NotificationAdapter.ViewHolder> {

    public interface OnNotificationClickListener {
        void onNotificationClick(NotificationResponse notification);
        void onNotificationLongClick(NotificationResponse notification);
    }

    private final List<NotificationResponse> notifications;
    private final OnNotificationClickListener listener;

    public NotificationAdapter(List<NotificationResponse> notifications,
                               OnNotificationClickListener listener) {
        this.notifications = notifications;
        this.listener = listener;
    }

    @NonNull
    @Override
    public ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        View v = LayoutInflater.from(parent.getContext())
                .inflate(R.layout.item_notification, parent, false);
        return new ViewHolder(v);
    }

    @Override
    public void onBindViewHolder(@NonNull ViewHolder holder, int position) {
        NotificationResponse n = notifications.get(position);
        holder.bind(n, listener);
    }

    @Override
    public int getItemCount() { return notifications.size(); }

    public void markRead(String notificationId) {
        for (int i = 0; i < notifications.size(); i++) {
            if (notificationId.equals(notifications.get(i).id)) {
                notifications.get(i).isRead = true;
                notifyItemChanged(i);
                break;
            }
        }
    }

    public void remove(String notificationId) {
        for (int i = 0; i < notifications.size(); i++) {
            if (notificationId.equals(notifications.get(i).id)) {
                notifications.remove(i);
                notifyItemRemoved(i);
                break;
            }
        }
    }

    public void markAllRead() {
        for (NotificationResponse n : notifications) {
            n.isRead = true;
        }
        notifyDataSetChanged();
    }

    // ── ViewHolder ────────────────────────────────────────────────────────────

    static class ViewHolder extends RecyclerView.ViewHolder {
        private final View       unreadDot;
        private final ImageView  icon;
        private final TextView   tvTitle;
        private final TextView   tvMessage;
        private final TextView   tvTime;

        ViewHolder(@NonNull View itemView) {
            super(itemView);
            unreadDot = itemView.findViewById(R.id.viewUnreadDot);
            icon      = itemView.findViewById(R.id.ivNotificationIcon);
            tvTitle   = itemView.findViewById(R.id.tvNotificationTitle);
            tvMessage = itemView.findViewById(R.id.tvNotificationMessage);
            tvTime    = itemView.findViewById(R.id.tvNotificationTime);
        }

        void bind(NotificationResponse n, OnNotificationClickListener listener) {
            tvTitle.setText(n.title);
            tvMessage.setText(n.message);
            tvTime.setText(formatTime(itemView.getContext(), n.createdAt));

            // Unread styling
            if (!n.isRead) {
                unreadDot.setVisibility(View.VISIBLE);
                tvTitle.setTypeface(null, Typeface.BOLD);
            } else {
                unreadDot.setVisibility(View.INVISIBLE);
                tvTitle.setTypeface(null, Typeface.NORMAL);
            }

            // Icon by notification type
            icon.setImageResource(getIconForType(n.notificationType));

            itemView.setOnClickListener(v -> {
                if (listener != null) listener.onNotificationClick(n);
            });
            itemView.setOnLongClickListener(v -> {
                if (listener != null) listener.onNotificationLongClick(n);
                return true;
            });
        }

        private int getIconForType(String type) {
            if (type == null) return R.drawable.ic_notification_generic;
            switch (type) {
                case "USER_COMPLAINT_SUBMITTED":
                case "ADMIN_NEW_COMPLAINT":
                    return R.drawable.ic_notification_submit;
                case "USER_COMPLAINT_VERIFIED":
                    return R.drawable.ic_notification_verified;
                case "USER_WORKER_ASSIGNED":
                case "WORKER_NEW_ASSIGNMENT":
                    return R.drawable.ic_notification_assigned;
                case "USER_REPAIR_STARTED":
                    return R.drawable.ic_notification_progress;
                case "USER_REPAIR_COMPLETED":
                case "ADMIN_REPAIR_COMPLETED":
                    return R.drawable.ic_notification_completed;
                case "USER_COMPLAINT_RESOLVED":
                    return R.drawable.ic_notification_resolved;
                case "USER_REWORK_REQUIRED":
                case "WORKER_REWORK_REQUIRED":
                    return R.drawable.ic_notification_rework;
                case "WORKER_ASSIGNMENT_REASSIGNED":
                case "WORKER_ASSIGNMENT_CANCELLED":
                    return R.drawable.ic_notification_reassigned;
                default:
                    return R.drawable.ic_notification_generic;
            }
        }

        private String formatTime(Context ctx, String isoTime) {
            if (isoTime == null) return "";
            try {
                SimpleDateFormat parser = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US);
                parser.setTimeZone(TimeZone.getTimeZone("UTC"));
                Date date = parser.parse(isoTime.replace("Z", "").split("\\.")[0]);
                if (date == null) return isoTime;

                long diffMs = System.currentTimeMillis() - date.getTime();
                long diffMin  = diffMs / 60000;
                long diffHour = diffMin / 60;
                long diffDay  = diffHour / 24;

                if (diffMin < 1)   return "Just now";
                if (diffMin < 60)  return diffMin + "m ago";
                if (diffHour < 24) return diffHour + "h ago";
                if (diffDay < 7)   return diffDay + "d ago";

                SimpleDateFormat display = new SimpleDateFormat("MMM d", Locale.getDefault());
                return display.format(date);
            } catch (ParseException e) {
                return isoTime.substring(0, Math.min(10, isoTime.length()));
            }
        }
    }
}
