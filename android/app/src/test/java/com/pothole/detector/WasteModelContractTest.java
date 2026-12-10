package com.pothole.detector;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.pothole.detector.data.api.AssignmentDetailResponse;
import com.pothole.detector.data.api.AssignmentResponse;
import com.pothole.detector.data.api.MapMarkerResponse;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.api.WastePredictResponse;
import com.pothole.detector.data.local.AppDatabase;
import com.pothole.detector.data.local.DetectionEntity;
import org.junit.Test;
import java.util.Arrays;
import java.util.List;
import static org.junit.Assert.*;

/**
 * Unit tests for Phase 2 Android waste integration models, Gson contracts, and Room migration.
 */
public class WasteModelContractTest {

    private final Gson gson = new GsonBuilder().serializeNulls().create();

    @Test
    public void roomMigration_isVersion3To4() {
        assertEquals(3, AppDatabase.MIGRATION_3_4.startVersion);
        assertEquals(4, AppDatabase.MIGRATION_3_4.endVersion);
    }

    @Test
    public void detectionEntity_defaultsToPothole() {
        DetectionEntity entity = new DetectionEntity();
        assertEquals("POTHOLE", entity.complaintType);
        assertNull(entity.wasteCategory);
        assertNull(entity.wasteConfidence);
        assertFalse(entity.isManualWasteSelection);
    }

    @Test
    public void wastePredictResponse_deserializesAllFourClasses() {
        String json = "{"
                + "\"predicted_class\":\"Organic\","
                + "\"confidence\":0.878149,"
                + "\"probabilities\":{\"Hazardous\":0.078605,\"Non-Recyclable\":0.038783,\"Organic\":0.878149,\"Recyclable\":0.004462},"
                + "\"low_confidence\":false,"
                + "\"confidence_threshold\":0.6,"
                + "\"model_version\":\"waste_mobilenetv2_h5\","
                + "\"inference_time_ms\":180.5,"
                + "\"image_width\":1024,"
                + "\"image_height\":681"
                + "}";
        WastePredictResponse res = gson.fromJson(json, WastePredictResponse.class);
        assertEquals("Organic", res.predictedClass);
        assertEquals(0.878149f, res.confidence, 0.0001f);
        assertFalse(res.lowConfidence);
        assertEquals(0.6f, res.confidenceThreshold, 0.001f);
        List<String> expected = Arrays.asList("Hazardous", "Non-Recyclable", "Organic", "Recyclable");
        assertTrue(res.probabilities.keySet().containsAll(expected));
        assertEquals(4, res.probabilities.size());
    }

    @Test
    public void reportAndAssignmentResponses_deserializeWasteMetadata() {
        String reportJson = "{"
                + "\"id\":\"11111111-1111-1111-1111-111111111111\","
                + "\"complaint_type\":\"WASTE\","
                + "\"waste_category\":\"Hazardous\","
                + "\"waste_confidence\":0.95,"
                + "\"waste_manual_override\":true,"
                + "\"severity\":\"high\","
                + "\"priority\":\"high\","
                + "\"status\":\"assigned\""
                + "}";
        ReportResponse report = gson.fromJson(reportJson, ReportResponse.class);
        assertEquals("WASTE", report.complaintType);
        assertEquals("Hazardous", report.wasteCategory);
        assertEquals(0.95f, report.wasteConfidence, 0.001f);
        assertTrue(Boolean.TRUE.equals(report.wasteManualOverride));

        MapMarkerResponse marker = gson.fromJson(reportJson, MapMarkerResponse.class);
        assertEquals("WASTE", marker.complaintType);
        assertEquals("Hazardous", marker.wasteCategory);

        String assignJson = "{\"assignment_id\":\"a1\",\"complaint_id\":\"1111\",\"report\":" + reportJson + "}";
        AssignmentResponse asgn = gson.fromJson(assignJson, AssignmentResponse.class);
        assertEquals("WASTE", asgn.report.complaintType);
        assertEquals("Hazardous", asgn.report.wasteCategory);

        AssignmentDetailResponse detail = gson.fromJson(assignJson, AssignmentDetailResponse.class);
        assertEquals("WASTE", detail.report.complaintType);
        assertTrue(Boolean.TRUE.equals(detail.report.wasteManualOverride));
    }
}
