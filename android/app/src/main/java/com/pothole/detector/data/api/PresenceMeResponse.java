package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response model for GET /api/v1/presence/me
 * Returns the calling user's/worker's own current presence status.
 */
public class PresenceMeResponse {

    @SerializedName("entity_id")
    public String entityId;             // UUID of user or worker

    @SerializedName("role")
    public String role;                 // "user" or "worker"

    @SerializedName("presence_status")
    public String presenceStatus;       // "online" or "offline"

    @SerializedName("availability_status")
    public String availabilityStatus;   // "available" / "busy" / "offline" (workers only, null for users)

    @SerializedName("last_seen")
    public String lastSeen;             // ISO 8601 timestamp (server time), may be null
}
