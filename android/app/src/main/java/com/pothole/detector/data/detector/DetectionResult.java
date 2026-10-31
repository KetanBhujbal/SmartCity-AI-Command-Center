package com.pothole.detector.data.detector;

import java.util.List;

public class DetectionResult {
    public final List<BoundingBox> boxes;
    public final long inferenceTimeMs;
    public final int imageWidth, imageHeight;
    public final boolean isPlaceholder;

    public DetectionResult(List<BoundingBox> boxes, long inferenceTimeMs,
                           int imageWidth, int imageHeight, boolean isPlaceholder) {
        this.boxes = boxes;
        this.inferenceTimeMs = inferenceTimeMs;
        this.imageWidth = imageWidth;
        this.imageHeight = imageHeight;
        this.isPlaceholder = isPlaceholder;
    }

    public boolean hasPothole() { return !boxes.isEmpty(); }

    public BoundingBox getBestBox() {
        if (boxes.isEmpty()) return null;
        BoundingBox best = boxes.get(0);
        for (BoundingBox b : boxes) {
            if (b.confidence > best.confidence) best = b;
        }
        return best;
    }

    /**
     * Severity is based on a combined score:
     *   - Number of potholes detected          (count weight)
     *   - Total area of all bounding boxes     (size weight)
     *   - Max confidence of any detection      (confidence weight)
     *
     * This prevents a single small box from driving a "low" score
     * when multiple large potholes are present.
     *
     * Score bands (empirically tuned for YOLOv8 pothole model):
     *   score >= 2.0  → HIGH
     *   score >= 1.0  → MEDIUM
     *   else          → LOW
     */
    public String getSeverity() {
        if (boxes.isEmpty()) return "LOW";

        int count = boxes.size();
        float totalArea = 0f;
        float maxConf = 0f;
        for (BoundingBox b : boxes) {
            totalArea += b.getAreaRatio();
            if (b.confidence > maxConf) maxConf = b.confidence;
        }

        // Normalise total area to [0,1] — assume max realistic total area is ~0.5
        float normArea = Math.min(totalArea / 0.5f, 1.0f);
        // Normalise count — 1 pothole = 0.33, 2 = 0.67, 3+ = 1.0
        float normCount = Math.min(count / 3.0f, 1.0f);

        // Weighted score: confidence 35%, area 40%, count 25%
        float score = (maxConf * 0.35f) + (normArea * 0.40f) + (normCount * 0.25f);

        if (score >= 0.60f) return "HIGH";
        if (score >= 0.35f) return "MEDIUM";
        return "LOW";
    }

    public String getPriority() {
        String sev = getSeverity();
        switch (sev) {
            case "HIGH":   return "HIGH";
            case "MEDIUM": return "MEDIUM";
            default:       return "LOW";
        }
    }

    public static DetectionResult empty() {
        return new DetectionResult(java.util.Collections.emptyList(), 0, 0, 0, true);
    }
}

