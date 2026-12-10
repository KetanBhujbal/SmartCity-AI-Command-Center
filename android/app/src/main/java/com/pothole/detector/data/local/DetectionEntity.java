package com.pothole.detector.data.local;

import androidx.annotation.NonNull;
import androidx.room.Entity;
import androidx.room.PrimaryKey;

@Entity(tableName = "detection_history")
public class DetectionEntity {
    @PrimaryKey
    @NonNull
    public String id = "";
    public String imageUri;
    public double latitude;
    public double longitude;
    public String address;
    public float  confidence;
    public float  bboxX, bboxY, bboxWidth, bboxHeight;
    public int    imageWidth, imageHeight;
    public String severity;
    public String priority;
    public int    inferenceTimeMs;
    public boolean isPlaceholder;
    public long   timestamp;          // local epoch ms
    public boolean submittedToServer;
    public String serverId;           // UUID from backend
    public String serverImageUrl;     // absolute URL on backend
    public String serverStatus;       // latest status synced from server (pending/verified/resolved…)

    @NonNull
    public String complaintType = "POTHOLE"; // POTHOLE | WASTE
    public String wasteCategory;
    public Float  wasteConfidence;
    public boolean isManualWasteSelection;
}
