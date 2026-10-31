package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.List;
import java.util.Map;

/**
 * Response model for POST /api/v1/reports/analyze-dual.
 *
 * IMPORTANT: all fields strictly mirror the backend DualAnalysisResponse schema.
 *
 * Field notes:
 *   - confidence fields = YOLO model detection confidence, NOT pothole severity
 *   - measurements fields are pixel-based, NOT real-world metres
 *   - depth_cue is a VISUAL ESTIMATE, not a physical measurement in centimetres
 *   - is_placeholder = true means the COCO generic fallback model was used
 */
public class DualAnalysisResponse {

    @SerializedName("success")
    public boolean success;

    @SerializedName("top_view")
    public TopView topView;

    @SerializedName("side_view")
    public SideView sideView;

    @SerializedName("combined_assessment")
    public CombinedAssessment combinedAssessment;

    @SerializedName("top_view_inference_ms")
    public Float topViewInferenceMs;

    @SerializedName("side_view_inference_ms")
    public Float sideViewInferenceMs;

    @SerializedName("model_info")
    public Map<String, Object> modelInfo;

    @SerializedName("error")
    public String error;

    @SerializedName("warnings")
    public List<String> warnings;

    @SerializedName("photo_requests")
    public List<PhotoRequest> photoRequests;

    @SerializedName("can_submit_with_unknown")
    public boolean canSubmitWithUnknown = true;

    public static class PhotoRequest {
        @SerializedName("view")
        public String view;
        @SerializedName("reason")
        public String reason;
    }


    // ── Nested: Top View ──────────────────────────────────────────────────────

    public static class TopView {
        /** True if YOLO detected a pothole in the top-view image. */
        @SerializedName("detected")
        public boolean detected;

        /**
         * YOLO model confidence (0.0–1.0).
         * This is detection confidence, NOT a severity score.
         */
        @SerializedName("confidence")
        public float confidence;

        /**
         * Pixel-based bounding box measurements.
         * Keys: bbox_width_px, bbox_height_px, area_ratio, bbox_x_norm,
         *       bbox_y_norm, bbox_w_norm, bbox_h_norm, image_width, image_height
         * NOTE: These are pixel-based estimates, NOT real-world metres.
         */
        @SerializedName("measurements")
        public Map<String, Object> measurements;

        /** Image quality assessment: "good", "poor", or "unknown". */
        @SerializedName("image_quality")
        public String imageQuality;

        /** Pothole area class: "small", "medium", "large", "not_detected", or "unknown". */
        @SerializedName("area_class")
        public String areaClass;

        /** True if the COCO generic fallback model was used (not pothole-specific). */
        @SerializedName("is_placeholder")
        public boolean isPlaceholder;
    }


    // ── Nested: Side View ─────────────────────────────────────────────────────

    public static class SideView {
        /** True if YOLO detected a pothole in the side-view image. */
        @SerializedName("detected")
        public boolean detected;

        /**
         * YOLO model confidence (0.0–1.0).
         * This is detection confidence, NOT a severity score.
         */
        @SerializedName("confidence")
        public float confidence;

        /**
         * Visual depth cue classification.
         * Values: "low" | "moderate" | "high" | "unavailable"
         *
         * IMPORTANT: This is a VISUAL ESTIMATE from a single RGB photograph.
         * It is NOT a physical depth measurement in centimetres.
         */
        @SerializedName("depth_cue")
        public String depthCue;

        /**
         * How the depth was estimated.
         * Values: "visual_estimate" | "not_detected" | "error"
         */
        @SerializedName("measurement_status")
        public String measurementStatus;

        /** Human-readable observation about visible road deformation. */
        @SerializedName("deformation_notes")
        public String deformationNotes;

        /** True if the COCO generic fallback model was used. */
        @SerializedName("is_placeholder")
        public boolean isPlaceholder;
    }


    // ── Nested: Combined Assessment ───────────────────────────────────────────

    public static class CombinedAssessment {
        /**
         * Combined pothole severity from both views.
         * Values: "LOW" | "MEDIUM" | "HIGH"
         */
        @SerializedName("severity")
        public String severity;

        /**
         * Priority score (0–100).
         * Provisional configurable weighted formula.
         * NOT a certified engineering measurement.
         */
        @SerializedName("priority_score")
        public float priorityScore;

        /**
         * Priority category.
         * Values: "LOW PRIORITY" | "MEDIUM PRIORITY" | "HIGH PRIORITY" | "CRITICAL PRIORITY"
         */
        @SerializedName("priority_category")
        public String priorityCategory;

        /**
         * Quality of this assessment.
         * Values: "HIGH" | "MEDIUM" | "LOW" | "REVIEW REQUIRED"
         */
        @SerializedName("assessment_quality")
        public String assessmentQuality;

        /** True if an admin should manually review this report. */
        @SerializedName("manual_review_required")
        public boolean manualReviewRequired;

        /** True if top-view and side-view assessments significantly disagree. */
        @SerializedName("views_disagree")
        public boolean viewsDisagree;

        /** Transparent human-readable explanation of how the assessment was made. */
        @SerializedName("explanation")
        public String explanation;
    }
}
