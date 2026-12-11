package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Request body for POST /api/v1/workers/location (worker identity is read from JWT).
 */
public class WorkerLocationRequest {

    @SerializedName("latitude")
    public final double latitude;

    @SerializedName("longitude")
    public final double longitude;

    @SerializedName("accuracy_m")
    public final Double accuracyM;

    public WorkerLocationRequest(double latitude, double longitude, Double accuracyM) {
        this.latitude = latitude;
        this.longitude = longitude;
        this.accuracyM = accuracyM;
    }
}
