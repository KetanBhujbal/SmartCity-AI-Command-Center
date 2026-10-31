package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.Map;

public class NotificationResponse {
    @SerializedName("id")               public String id;
    @SerializedName("notification_type") public String notificationType;
    @SerializedName("title")            public String title;
    @SerializedName("message")          public String message;
    @SerializedName("complaint_id")     public String complaintId;
    @SerializedName("assignment_id")    public String assignmentId;
    @SerializedName("is_read")          public boolean isRead;
    @SerializedName("created_at")       public String createdAt;
    @SerializedName("read_at")          public String readAt;
    @SerializedName("metadata")         public Map<String, Object> metadata;
}
