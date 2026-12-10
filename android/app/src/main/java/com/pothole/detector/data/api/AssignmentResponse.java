package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.List;

/**
 * Assignment response model from GET /api/v1/assignments/my
 * Wraps both the assignment details and the embedded report info.
 */
public class AssignmentResponse {

    @SerializedName("assignment_id")
    public String assignmentId;

    @SerializedName("complaint_id")
    public String complaintId;

    @SerializedName("assigned_at")
    public String assignedAt;

    @SerializedName("started_at")
    public String startedAt;

    @SerializedName("completed_at")
    public String completedAt;

    @SerializedName("status")
    public String status;           // assigned | in_progress | completed_by_worker

    @SerializedName("completion_notes")
    public String completionNotes;

    @SerializedName("after_image_url")
    public String afterImageUrl;

    @SerializedName("rejection_reason")
    public String rejectionReason;

    // Embedded report info
    @SerializedName("report")
    public EmbeddedReport report;

    public static class EmbeddedReport {

        @SerializedName("id")
        public String id;

        @SerializedName("complaint_type")
        public String complaintType;

        @SerializedName("waste_category")
        public String wasteCategory;

        @SerializedName("waste_confidence")
        public Double wasteConfidence;

        @SerializedName("image_url")
        public String imageUrl;

        @SerializedName("severity")
        public String severity;

        @SerializedName("priority")
        public String priority;

        @SerializedName("latitude")
        public double latitude;

        @SerializedName("longitude")
        public double longitude;

        @SerializedName("address")
        public String address;

        @SerializedName("confidence")
        public double confidence;

        @SerializedName("status")
        public String status;

        @SerializedName("created_at")
        public String createdAt;
    }
}
