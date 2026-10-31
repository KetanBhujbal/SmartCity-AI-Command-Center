package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

public class MapMarkerResponse {
    public String id;
    public double latitude, longitude;
    public String severity, priority, status, address;
    public float confidence;
    @SerializedName("detected_at") public String detectedAt;
    @SerializedName("image_url")   public String imageUrl;   // Phase 6: for details navigation
}
