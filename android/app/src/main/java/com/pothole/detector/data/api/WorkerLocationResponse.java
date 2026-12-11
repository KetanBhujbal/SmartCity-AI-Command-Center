package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response body from POST /api/v1/workers/location.
 */
public class WorkerLocationResponse {

    @SerializedName("status")
    public String status;

    @SerializedName("latitude")
    public double latitude;

    @SerializedName("longitude")
    public double longitude;

    @SerializedName("location_updated_at")
    public String locationUpdatedAt;

    @SerializedName("location_accuracy_m")
    public Double locationAccuracyM;
}
