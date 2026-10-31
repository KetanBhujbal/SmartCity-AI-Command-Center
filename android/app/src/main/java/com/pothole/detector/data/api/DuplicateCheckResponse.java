package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response from POST /api/v1/reports/check-duplicate
 *
 * Mirrors the backend DuplicateCheckResponse Pydantic schema.
 */
public class DuplicateCheckResponse {

    @SerializedName("possible_duplicate")
    public boolean possibleDuplicate;

    @SerializedName("similarity")
    public float similarity;           // 0–100

    @SerializedName("distance_meters")
    public float distanceMeters;

    @SerializedName("existing_report_id")
    public String existingReportId;    // UUID string, nullable

    @SerializedName("existing_report_status")
    public String existingReportStatus; // nullable

    @SerializedName("existing_image_url")
    public String existingImageUrl;    // nullable
}
