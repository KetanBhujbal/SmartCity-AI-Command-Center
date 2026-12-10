package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.Map;

/**
 * Response model for POST /api/v1/waste/predict.
 */
public class WastePredictResponse {

    @SerializedName("predicted_class")
    public String predictedClass;

    @SerializedName("confidence")
    public float confidence;

    @SerializedName("probabilities")
    public Map<String, Float> probabilities;

    @SerializedName("low_confidence")
    public boolean lowConfidence;

    @SerializedName("confidence_threshold")
    public float confidenceThreshold;

    @SerializedName("model_version")
    public String modelVersion;

    @SerializedName("inference_time_ms")
    public float inferenceTimeMs;

    @SerializedName("image_width")
    public int imageWidth;

    @SerializedName("image_height")
    public int imageHeight;
}
