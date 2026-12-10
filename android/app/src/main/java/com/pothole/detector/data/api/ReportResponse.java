package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.List;
import java.util.Map;

public class ReportResponse {
    public String id;
    @SerializedName("image_url") public String imageUrl;
    public double latitude, longitude;
    public String address;
    public float confidence;
    @SerializedName("bbox_x")      public float bboxX;
    @SerializedName("bbox_y")      public float bboxY;
    @SerializedName("bbox_width")  public float bboxWidth;
    @SerializedName("bbox_height") public float bboxHeight;
    @SerializedName("image_width")  public int imageWidth;
    @SerializedName("image_height") public int imageHeight;
    @SerializedName("pothole_area_ratio") public float potholeAreaRatio;
    public String severity, priority, status, notes;
    @SerializedName("report_type") public String reportType;
    @SerializedName("combined_severity") public String combinedSeverity;
    @SerializedName("priority_score") public Float priorityScore;
    @SerializedName("priority_category") public String priorityCategory;
    @SerializedName("assessment_quality") public String assessmentQuality;
    @SerializedName("top_view_image_path") public String topViewImagePath;
    @SerializedName("side_view_image_path") public String sideViewImagePath;
    @SerializedName("complaint_type") public String complaintType;
    @SerializedName("waste_category") public String wasteCategory;
    @SerializedName("waste_confidence") public Float wasteConfidence;
    @SerializedName("waste_probabilities") public Map<String, Float> wasteProbabilities;
    @SerializedName("waste_manual_override") public Boolean wasteManualOverride;
    @SerializedName("detected_at") public String detectedAt;
    @SerializedName("created_at")  public String createdAt;
    @SerializedName("updated_at")  public String updatedAt;
    public AssignmentInfo assignment;

    public static class AssignmentInfo {
        @SerializedName("assignment_id") public String assignmentId;
        public String status;
        @SerializedName("worker_id") public String workerId;
        @SerializedName("worker_name") public String workerName;
    }
}
