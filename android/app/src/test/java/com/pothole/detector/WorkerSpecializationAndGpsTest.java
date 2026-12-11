package com.pothole.detector;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.pothole.detector.data.WorkerLocationManager;
import com.pothole.detector.data.api.WorkerLocationRequest;
import com.pothole.detector.data.api.WorkerProfile;
import com.pothole.detector.data.local.AuthPrefs;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Unit tests for Phase 9 Android worker specialization display and GPS payload validation.
 */
public class WorkerSpecializationAndGpsTest {

    private final Gson gson = new GsonBuilder().create();

    @Test
    public void workerTypeDisplayLabels_matchExpectedDomains() {
        assertEquals(
                "Pothole Worker / Road Maintenance",
                AuthPrefs.formatWorkerTypeLabel("POTHOLE")
        );
        assertEquals(
                "Waste Worker / Waste Management",
                AuthPrefs.formatWorkerTypeLabel("WASTE")
        );
        assertEquals(
                "Unclassified (Pending Admin Setup)",
                AuthPrefs.formatWorkerTypeLabel(null)
        );
        assertEquals(
                "Unclassified (Pending Admin Setup)",
                AuthPrefs.formatWorkerTypeLabel("")
        );
    }

    @Test
    public void workerProfile_andLocationRequest_serializeCleanly() {
        String profileJson = "{"
                + "\"id\":\"uuid-1\","
                + "\"worker_id\":\"WRK-009\","
                + "\"full_name\":\"Rohan\","
                + "\"worker_type\":\"WASTE\","
                + "\"area\":\"Ward 9\","
                + "\"location_accuracy_m\":8.5"
                + "}";
        WorkerProfile profile = gson.fromJson(profileJson, WorkerProfile.class);
        assertEquals("WASTE", profile.workerType);
        assertEquals("Ward 9", profile.area);
        assertEquals(8.5, profile.locationAccuracyM, 0.01);

        WorkerLocationRequest req = new WorkerLocationRequest(18.5204, 73.8567, 12.0);
        String bodyJson = gson.toJson(req);
        assertTrue(bodyJson.contains("\"latitude\":18.5204"));
        assertTrue(bodyJson.contains("\"longitude\":73.8567"));
        assertTrue(bodyJson.contains("\"accuracy_m\":12.0"));
        assertFalse(bodyJson.contains("worker_id"));
    }

    @Test
    public void coordinateValidation_rejectsOutOfRangeOrZeroOrigin() {
        assertTrue(WorkerLocationManager.isValidCoordinate(18.5204, 73.8567));
        assertFalse(WorkerLocationManager.isValidCoordinate(0.0, 0.0));
        assertFalse(WorkerLocationManager.isValidCoordinate(95.0, 73.85));
        assertFalse(WorkerLocationManager.isValidCoordinate(18.5, -181.0));
        assertFalse(WorkerLocationManager.isValidCoordinate(Double.NaN, 73.8));
    }
}
