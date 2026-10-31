package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response model for GET /api/v1/reports/{id}
 * Used by DetailsFragment when navigating from the map (server UUID passed as detectionId).
 */
public class ReportDetailResponse {
    public String id;
    @SerializedName("image_url")   public String imageUrl;
    public Double latitude;
    public Double longitude;
    public String address;
    public Float  confidence;
    @SerializedName("bbox_x")      public Float bboxX;
    @SerializedName("bbox_y")      public Float bboxY;
    @SerializedName("bbox_width")  public Float bboxWidth;
    @SerializedName("bbox_height") public Float bboxHeight;
    @SerializedName("image_width")  public Integer imageWidth;
    @SerializedName("image_height") public Integer imageHeight;
    @SerializedName("pothole_area_ratio") public Float potholeAreaRatio;
    public String severity;
    public String priority;
    public String status;
    public String notes;
    @SerializedName("detected_at") public String detectedAt;
    @SerializedName("created_at")  public String createdAt;
}
