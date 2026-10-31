package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response model for POST /api/v1/presence/heartbeat
 */
public class HeartbeatResponse {

    @SerializedName("status")
    public String status;       // "online"

    @SerializedName("last_seen")
    public String lastSeen;     // ISO 8601 timestamp (server time)

    @SerializedName("message")
    public String message;      // "Heartbeat recorded"
}
