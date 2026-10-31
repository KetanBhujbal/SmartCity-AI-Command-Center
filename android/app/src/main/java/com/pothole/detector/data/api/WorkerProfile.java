package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Retrofit response model for GET /api/v1/auth/worker-me
 */
public class WorkerProfile {

    @SerializedName("id")
    public String id;

    @SerializedName("worker_id")
    public String workerId;

    @SerializedName("full_name")
    public String fullName;

    @SerializedName("email")
    public String email;

    @SerializedName("mobile")
    public String mobile;

    @SerializedName("area")
    public String area;

    @SerializedName("latitude")
    public Double latitude;

    @SerializedName("longitude")
    public Double longitude;

    @SerializedName("specialization")
    public String specialization;

    @SerializedName("availability_status")
    public String availabilityStatus;

    @SerializedName("max_workload")
    public int maxWorkload;

    @SerializedName("is_active")
    public boolean isActive;

    @SerializedName("created_at")
    public String createdAt;
}
