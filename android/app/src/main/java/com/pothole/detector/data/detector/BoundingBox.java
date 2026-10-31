package com.pothole.detector.data.detector;

/**
 * A single bounding box from TFLite detection.
 * All coordinates are normalised (0.0–1.0).
 */
public class BoundingBox {
    public final float left, top, right, bottom, confidence;
    public final String label;

    public BoundingBox(float left, float top, float right, float bottom,
                       float confidence, String label) {
        this.left = left;
        this.top = top;
        this.right = right;
        this.bottom = bottom;
        this.confidence = confidence;
        this.label = label;
    }

    public float getWidth()     { return right - left; }
    public float getHeight()    { return bottom - top; }
    public float getAreaRatio() { return getWidth() * getHeight(); }
}
