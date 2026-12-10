package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Detailed assignment response from GET /api/v1/assignments/{id}/detail
 * Contains full report details plus reporter info.
 */
public class AssignmentDetailResponse {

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
    public String status;

    @SerializedName("completion_notes")
    public String completionNotes;

    @SerializedName("after_image_url")
    public String afterImageUrl;

    @SerializedName("rejection_reason")
    public String rejectionReason;

    @SerializedName("report")
    public DetailReport report;

    @SerializedName("reporter")
    public ReporterInfo reporter;

    public static class DetailReport {

        @SerializedName("id")
        public String id;

        @SerializedName("complaint_type")
        public String complaintType;

        @SerializedName("waste_category")
        public String wasteCategory;

        @SerializedName("waste_confidence")
        public Double wasteConfidence;

        @SerializedName("waste_manual_override")
        public Boolean wasteManualOverride;

        @SerializedName("image_url")
        public String imageUrl;

        @SerializedName("side_view_image_url")
        public String sideViewImageUrl;

        @SerializedName("measurement_summary")
        public String measurementSummary;

        @SerializedName("depth_note")
        public String depthNote;

        @SerializedName("combined_severity")
        public String combinedSeverity;

        @SerializedName("priority_category")
        public String priorityCategory;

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

        @SerializedName("notes")
        public String notes;

        @SerializedName("status")
        public String status;

        @SerializedName("created_at")
        public String createdAt;
    }

    public static class ReporterInfo {

        @SerializedName("name")
        public String name;

        @SerializedName("phone")
        public String phone;
    }
}
