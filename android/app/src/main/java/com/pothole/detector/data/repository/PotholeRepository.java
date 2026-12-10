package com.pothole.detector.data.repository;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.location.Address;
import android.location.Geocoder;
import android.net.Uri;
import android.util.Log;
import androidx.annotation.NonNull;
import com.google.gson.Gson;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.DualAnalysisResponse;
import com.pothole.detector.data.api.DuplicateCheckResponse;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.api.WastePredictResponse;
import com.pothole.detector.data.detector.BoundingBox;
import com.pothole.detector.data.detector.DetectionResult;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.data.local.DetectionDao;
import com.pothole.detector.data.local.DetectionEntity;
import dagger.hilt.android.qualifiers.ApplicationContext;
import okhttp3.MediaType;
import okhttp3.MultipartBody;
import okhttp3.RequestBody;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;
import javax.inject.Inject;
import javax.inject.Singleton;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.ConnectException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * Orchestrates the full submit flow:
 *   1. Compress image to JPEG ≤ 1 MB
 *   2. Reverse-geocode to address string  (GPS is now pre-captured by HomeFragment)
 *   3. POST multipart to /api/reports/
 *   4. Insert DetectionEntity into Room
 *
 * GPS is NO LONGER fetched here — it is captured by LocationViewModel before
 * the user even opens the camera/gallery.  The caller must pass lat/lng.
 */
@Singleton
public class PotholeRepository {

    private static final String TAG    = "PotholeRepository";
    private static final int    JPEG_Q  = 80;   // Compress quality
    private static final int    MAX_DIM = 1280;  // Resize longest side if larger

    private final ApiService      apiService;
    private final DetectionDao    dao;
    private final Context         ctx;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    // ── Callback interfaces ───────────────────────────────────────────────────

    public interface SubmitCallback {
        void onSuccess(ReportResponse report, String localId);
        void onError(String message, int httpCode);
    }

    public interface DuplicateCallback {
        void onResult(DuplicateCheckResponse result);
        void onError(String message);
    }

    public interface WastePredictCallback {
        void onSuccess(WastePredictResponse result);
        void onError(String message, int httpCode);
    }

    @Inject
    public PotholeRepository(
            ApiService apiService,
            DetectionDao dao,
            @ApplicationContext Context ctx) {
        this.apiService = apiService;
        this.dao        = dao;
        this.ctx        = ctx;
    }

    // ── Duplicate check ───────────────────────────────────────────────────────

    /**
     * Check whether the given image+location matches an existing report.
     *
     * Runs on the background executor; callback is delivered on that thread
     * (ViewModel posts to main via LiveData).
     *
     * @param imageUri  URI of the captured/selected image
     * @param lat       GPS latitude (pre-captured, mandatory)
     * @param lng       GPS longitude (pre-captured, mandatory)
     * @param callback  result callback
     */
    public void checkDuplicate(Uri imageUri, double lat, double lng,
                               DuplicateCallback callback) {
        checkDuplicate(imageUri, lat, lng, "POTHOLE", callback);
    }

    public void checkDuplicate(Uri imageUri, double lat, double lng,
                               String complaintType, DuplicateCallback callback) {
        executor.execute(() -> {
            try {
                byte[] jpegBytes = compressImage(imageUri);
                if (jpegBytes == null) {
                    callback.onError("Failed to read image for duplicate check");
                    return;
                }

                RequestBody imgBody = RequestBody.create(
                        MediaType.parse("image/jpeg"), jpegBytes);
                MultipartBody.Part imagePart = MultipartBody.Part
                        .createFormData("image", "check.jpg", imgBody);

                String typeVal = complaintType != null ? complaintType : "POTHOLE";
                Response<DuplicateCheckResponse> resp = apiService.checkDuplicateWithType(
                        imagePart,
                        toBody(lat),
                        toBody(lng),
                        toBody(typeVal)
                ).execute();

                if (resp.isSuccessful() && resp.body() != null) {
                    DuplicateCheckResponse body = resp.body();
                    Log.i(TAG, "check-duplicate possible=" + body.possibleDuplicate
                            + " sim=" + body.similarity
                            + " dist=" + body.distanceMeters
                            + " existing=" + body.existingReportId);
                    callback.onResult(body);
                } else {
                    String err = "Duplicate check HTTP " + resp.code();
                    Log.e(TAG, err + " body=" + parseErrorBody(resp));
                    callback.onError(err);
                }
            } catch (Exception e) {
                Log.e(TAG, "Duplicate check failed", e);
                callback.onError("Duplicate check failed: " + e.getMessage());
            }
        });
    }

    // ── Submit report ─────────────────────────────────────────────────────────

    /**
     * Full submit pipeline.
     *
     * GPS coordinates MUST be passed in — they are captured before the user
     * opens camera/gallery and reused here.
     *
     * @param imageUri              URI of the captured/selected image
     * @param result                AI detection result
     * @param lat                   Pre-captured GPS latitude (mandatory)
     * @param lng                   Pre-captured GPS longitude (mandatory)
     * @param userConfirmedDuplicate True when the user pressed "Submit Anyway"
     * @param callback              Success / error callback
     */
    public void submitReport(
            Uri imageUri,
            DetectionResult result,
            double lat,
            double lng,
            boolean userConfirmedDuplicate,
            SubmitCallback callback) {

        executor.execute(() -> {
            try {
                // ── 1. Compress image ─────────────────────────────────────────
                byte[] jpegBytes = compressImage(imageUri);
                if (jpegBytes == null) {
                    callback.onError("Failed to read image", 0);
                    return;
                }

                // ── 2. Reverse geocode ────────────────────────────────────────
                String address = reverseGeocode(lat, lng);

                // ── 3. Build bounding box values ──────────────────────────────
                float bboxX = 0f, bboxY = 0f, bboxW = 0.01f, bboxH = 0.01f;
                float confidence = 0f;
                if (result != null && !result.boxes.isEmpty()) {
                    BoundingBox box = result.boxes.get(0); // top detection
                    confidence = box.confidence;
                    bboxX = box.left;
                    bboxY = box.top;
                    bboxW = Math.max(0.001f, box.right  - box.left);
                    bboxH = Math.max(0.001f, box.bottom - box.top);
                }

                int imgW = result != null ? result.imageWidth  : 640;
                int imgH = result != null ? result.imageHeight : 640;
                long inferMs = result != null ? result.inferenceTimeMs : 0;
                String detectedAt = new SimpleDateFormat(
                        "yyyy-MM-dd'T'HH:mm:ss", Locale.US).format(new Date());

                // ── 4. Build multipart request ────────────────────────────────
                RequestBody imgBody = RequestBody.create(
                        MediaType.parse("image/jpeg"), jpegBytes);
                MultipartBody.Part imagePart = MultipartBody.Part
                        .createFormData("image", "pothole.jpg", imgBody);

                // ── 5. Attach auth token if logged in ─────────────────────────
                AuthPrefs authPrefs = new AuthPrefs(ctx);
                String bearerToken = authPrefs.isLoggedIn()
                        ? "Bearer " + authPrefs.getToken()
                        : null;

                Response<ReportResponse> response = apiService.submitReport(
                        bearerToken,
                        imagePart,
                        toBody(lat),
                        toBody(lng),
                        toBody(address != null ? address : ""),
                        toBody(confidence),
                        toBody(bboxX),
                        toBody(bboxY),
                        toBody(bboxW),
                        toBody(bboxH),
                        toBody(imgW),
                        toBody(imgH),
                        toBody(detectedAt),
                        toBody("yolov8n"),
                        toBody(inferMs),
                        toBody(userConfirmedDuplicate)
                ).execute();

                if (response.isSuccessful() && response.body() != null) {
                    ReportResponse report = response.body();

                    // ── 6. Persist to Room ────────────────────────────────────
                    String localId = UUID.randomUUID().toString();
                    DetectionEntity entity = buildEntity(
                            localId, report, imageUri, lat, lng, address,
                            confidence, bboxX, bboxY, bboxW, bboxH, imgW, imgH, inferMs);
                    dao.insert(entity);

                    callback.onSuccess(report, localId);

                } else {
                    String msg = parseErrorBody(response);
                    callback.onError(msg, response.code());
                }

            } catch (IOException e) {
                Log.e(TAG, "Network error", e);
                String msg = e.getMessage();
                if (msg != null && msg.contains("timeout"))
                    callback.onError("Connection timed out. Check server URL.", 0);
                else if (msg != null && msg.contains("Unable to resolve host"))
                    callback.onError("Cannot reach server. Check the URL in Settings.", 0);
                else
                    callback.onError("Network error: " + e.getMessage(), 0);
            } catch (Exception e) {
                Log.e(TAG, "Unexpected error", e);
                callback.onError("Unexpected error: " + e.getMessage(), 0);
            }
        });
    }

    // ── Backwards-compat overload (no GPS, no confirmation) ──────────────────
    // Kept so existing callers that don't yet pass GPS still compile.
    @Deprecated
    public void submitReport(Uri imageUri, DetectionResult result, SubmitCallback callback) {
        submitReport(imageUri, result, 0.0, 0.0, false, callback);
    }

    // ── Waste classification (inference only — NO complaint created) ──────────

    public void predictWaste(Uri imageUri, WastePredictCallback callback) {
        executor.execute(() -> {
            try {
                byte[] jpegBytes = compressImage(imageUri);
                if (jpegBytes == null) {
                    callback.onError("Could not read or decode the selected image. Please choose another image.", 0);
                    return;
                }

                RequestBody imgBody = RequestBody.create(
                        MediaType.parse("image/jpeg"), jpegBytes);
                MultipartBody.Part imagePart = MultipartBody.Part
                        .createFormData("image", "waste.jpg", imgBody);

                Response<WastePredictResponse> resp = apiService.predictWaste(imagePart).execute();
                if (resp.isSuccessful() && resp.body() != null) {
                    WastePredictResponse body = resp.body();
                    if (body.predictedClass == null || body.predictedClass.trim().isEmpty()) {
                        callback.onError("Prediction response was empty. Please retry or select a category manually.", resp.code());
                        return;
                    }
                    callback.onSuccess(body);
                } else {
                    String err = parseErrorBody(resp);
                    callback.onError(friendlyHttpError(resp.code(), err, "Waste prediction failed"), resp.code());
                }
            } catch (IOException e) {
                Log.e(TAG, "predictWaste network error", e);
                callback.onError(friendlyNetworkError(e), 0);
            } catch (Exception e) {
                Log.e(TAG, "predictWaste unexpected error", e);
                callback.onError("Unexpected error during waste analysis: " + e.getMessage(), 0);
            }
        });
    }

    // ── Submit waste complaint ────────────────────────────────────────────────

    public void submitWasteReport(
            Uri imageUri,
            String wasteCategory,
            Float wasteConfidence,
            Map<String, Float> probabilities,
            boolean manualOverride,
            String modelVersion,
            float inferenceTimeMs,
            double lat,
            double lng,
            boolean userConfirmedDuplicate,
            SubmitCallback callback) {

        executor.execute(() -> {
            try {
                byte[] jpegBytes = compressImage(imageUri);
                if (jpegBytes == null) {
                    callback.onError("Failed to read selected image.", 0);
                    return;
                }

                String address = reverseGeocode(lat, lng);

                RequestBody imgBody = RequestBody.create(
                        MediaType.parse("image/jpeg"), jpegBytes);
                MultipartBody.Part imagePart = MultipartBody.Part
                        .createFormData("image", "waste.jpg", imgBody);

                AuthPrefs authPrefs = new AuthPrefs(ctx);
                String bearerToken = authPrefs.isLoggedIn()
                        ? "Bearer " + authPrefs.getToken()
                        : null;

                String probsJson = (probabilities != null && !probabilities.isEmpty())
                        ? new Gson().toJson(probabilities)
                        : null;

                Response<ReportResponse> response = apiService.submitWasteReport(
                        bearerToken,
                        imagePart,
                        toBody(lat),
                        toBody(lng),
                        toBody(address != null ? address : ""),
                        toBody("WASTE"),
                        toBody(wasteCategory),
                        optionalBody(wasteConfidence),
                        optionalBody(probsJson),
                        toBody(manualOverride),
                        optionalBody(modelVersion != null ? modelVersion : "waste_mobilenetv2_h5"),
                        optionalBody(inferenceTimeMs >= 0 ? inferenceTimeMs : null),
                        toBody(userConfirmedDuplicate)
                ).execute();

                if (response.isSuccessful() && response.body() != null) {
                    ReportResponse report = response.body();
                    String localId = UUID.randomUUID().toString();
                    float confVal = wasteConfidence != null ? wasteConfidence : 0f;
                    DetectionEntity entity = buildEntity(
                            localId, report, imageUri, lat, lng, address,
                            confVal, 0f, 0f, 0f, 0f, 224, 224, (long) inferenceTimeMs);
                    entity.complaintType = "WASTE";
                    entity.wasteCategory = wasteCategory;
                    entity.wasteConfidence = wasteConfidence;
                    entity.isManualWasteSelection = manualOverride;
                    entity.serverStatus = report.status != null ? report.status : "pending";
                    dao.insert(entity);

                    callback.onSuccess(report, localId);
                } else {
                    String msg = parseErrorBody(response);
                    callback.onError(friendlyHttpError(response.code(), msg, "Submission failed"), response.code());
                }
            } catch (IOException e) {
                Log.e(TAG, "submitWasteReport network error", e);
                callback.onError(friendlyNetworkError(e), 0);
            } catch (Exception e) {
                Log.e(TAG, "submitWasteReport unexpected error", e);
                callback.onError("Unexpected error: " + e.getMessage(), 0);
            }
        });
    }

    private String friendlyNetworkError(IOException e) {
        if (e instanceof SocketTimeoutException
                || (e.getMessage() != null && e.getMessage().toLowerCase(Locale.US).contains("timeout"))) {
            return "Request timed out. The server may be busy—please check connection and retry.";
        }
        if (e instanceof ConnectException || e instanceof UnknownHostException
                || (e.getMessage() != null && e.getMessage().contains("Unable to resolve host"))) {
            return "Backend server unreachable. Verify the server is running and check the URL in Settings.";
        }
        return "Network error: " + (e.getMessage() != null ? e.getMessage() : "connection failed");
    }

    private String friendlyHttpError(int code, String serverMsg, String fallback) {
        if (code == 415 || code == 422) {
            return serverMsg != null && !serverMsg.isEmpty() ? serverMsg : "Invalid image or complaint data (" + code + ").";
        }
        if (code == 503) {
            return "Waste classification service is temporarily unavailable (503). You can retry or select a category manually.";
        }
        if (serverMsg != null && !serverMsg.isEmpty()) return serverMsg;
        return fallback + " (HTTP " + code + ")";
    }

    // ── Dual-view analysis callback interface ─────────────────────────────────

    public interface DualAnalysisCallback {
        void onSuccess(DualAnalysisResponse response);
        void onError(String message);
    }

    // ── Analyze dual (inference only — NO complaint created) ─────────────────

    /**
     * Submit both top-view and side-view images for YOLO inference and severity assessment.
     *
     * This does NOT create a complaint. Call submitDualReport() after the user confirms.
     *
     * @param topViewUri   URI of the top-view photo (captured from above)
     * @param sideViewUri  URI of the side-view photo (from a low side angle)
     * @param lat          GPS latitude (mandatory — must not be 0,0)
     * @param lng          GPS longitude (mandatory — must not be 0,0)
     * @param callback     DualAnalysisCallback with result or error
     */
    public void analyzeDual(
            Uri topViewUri,
            Uri sideViewUri,
            List<Uri> extraUris,
            double lat,
            double lng,
            String roadType,
            String trafficImportance,
            Double referenceLengthCm,
            Double referenceLengthPx,
            Double pixelsPerCm,
            Double depthReferenceCm,
            Double depthReferencePx,
            DualAnalysisCallback callback) {

        executor.execute(() -> {
            try {
                // Compress both images
                byte[] topBytes  = compressImage(topViewUri);
                byte[] sideBytes = compressImage(sideViewUri);

                if (topBytes == null) {
                    callback.onError("Failed to read top-view image.");
                    return;
                }
                if (sideBytes == null) {
                    callback.onError("Failed to read side-view image.");
                    return;
                }

                // Build multipart parts
                RequestBody topBody  = RequestBody.create(MediaType.parse("image/jpeg"), topBytes);
                RequestBody sideBody = RequestBody.create(MediaType.parse("image/jpeg"), sideBytes);
                MultipartBody.Part topPart  = MultipartBody.Part.createFormData("top_view_image",  "top.jpg",  topBody);
                MultipartBody.Part sidePart = MultipartBody.Part.createFormData("side_view_image", "side.jpg", sideBody);

                Response<DualAnalysisResponse> resp = apiService.analyzeDual(
                        topPart, sidePart,
                        extraParts(extraUris),
                        toBody(lat),
                        toBody(lng),
                        optionalBody(roadType),
                        optionalBody(trafficImportance),
                        optionalBody(referenceLengthCm),
                        optionalBody(referenceLengthPx),
                        optionalBody(pixelsPerCm),
                        optionalBody(depthReferenceCm),
                        optionalBody(depthReferencePx)
                ).execute();

                if (resp.isSuccessful() && resp.body() != null) {
                    DualAnalysisResponse body = resp.body();
                    Log.i(TAG, "analyze-dual success: severity="
                            + (body.combinedAssessment != null ? body.combinedAssessment.severity : "null")
                            + " score="
                            + (body.combinedAssessment != null ? body.combinedAssessment.priorityScore : "null"));
                    callback.onSuccess(body);
                } else {
                    String err = parseErrorBody(resp);
                    Log.e(TAG, "analyze-dual HTTP " + resp.code() + ": " + err);
                    callback.onError("Analysis failed (HTTP " + resp.code() + "): " + err);
                }

            } catch (IOException e) {
                Log.e(TAG, "analyze-dual network error", e);
                callback.onError("Network error: " + e.getMessage());
            } catch (Exception e) {
                Log.e(TAG, "analyze-dual unexpected error", e);
                callback.onError("Unexpected error: " + e.getMessage());
            }
        });
    }

    // ── Submit dual-view complaint ────────────────────────────────────────────

    /**
     * Full dual-view submission pipeline.
     *
     * Steps:
     *   1. Compress both images.
     *   2. Reverse-geocode the GPS location.
     *   3. POST to /api/v1/reports/submit-dual (server re-runs YOLO — client values not trusted).
     *   4. Persist DetectionEntity to Room with server-assigned ID.
     *
     * @param topViewUri              URI of top-view photo
     * @param sideViewUri             URI of side-view photo
     * @param lat                     GPS latitude (mandatory)
     * @param lng                     GPS longitude (mandatory)
     * @param userConfirmedDuplicate  true when user clicked "Submit Anyway"
     * @param callback                SubmitCallback with result or error
     */
    public void submitDualReport(
            Uri topViewUri,
            Uri sideViewUri,
            List<Uri> extraUris,
            double lat,
            double lng,
            boolean userConfirmedDuplicate,
            String roadType,
            String trafficImportance,
            Double referenceLengthCm,
            Double referenceLengthPx,
            Double pixelsPerCm,
            Double depthReferenceCm,
            Double depthReferencePx,
            SubmitCallback callback) {

        executor.execute(() -> {
            try {
                // ── 1. Compress both images ────────────────────────────────────
                byte[] topBytes  = compressImage(topViewUri);
                byte[] sideBytes = compressImage(sideViewUri);

                if (topBytes == null) {
                    callback.onError("Failed to read top-view image.", 0);
                    return;
                }
                if (sideBytes == null) {
                    callback.onError("Failed to read side-view image.", 0);
                    return;
                }

                // ── 2. Reverse geocode ─────────────────────────────────────────
                String address = reverseGeocode(lat, lng);

                // ── 3. Auth token ──────────────────────────────────────────────
                AuthPrefs authPrefs = new AuthPrefs(ctx);
                String bearerToken  = authPrefs.isLoggedIn()
                        ? "Bearer " + authPrefs.getToken()
                        : null;

                // ── 4. Build multipart parts ───────────────────────────────────
                RequestBody topBody  = RequestBody.create(MediaType.parse("image/jpeg"), topBytes);
                RequestBody sideBody = RequestBody.create(MediaType.parse("image/jpeg"), sideBytes);
                MultipartBody.Part topPart  = MultipartBody.Part.createFormData("top_view_image",  "top.jpg",  topBody);
                MultipartBody.Part sidePart = MultipartBody.Part.createFormData("side_view_image", "side.jpg", sideBody);

                // ── 5. Submit ──────────────────────────────────────────────────
                Response<ReportResponse> response = apiService.submitDualReport(
                        bearerToken,
                        topPart,
                        sidePart,
                        toBody(lat),
                        toBody(lng),
                        toBody(address != null ? address : ""),
                        toBody(userConfirmedDuplicate),
                        extraParts(extraUris),
                        optionalBody(roadType),
                        optionalBody(trafficImportance),
                        optionalBody(referenceLengthCm),
                        optionalBody(referenceLengthPx),
                        optionalBody(pixelsPerCm),
                        optionalBody(depthReferenceCm),
                        optionalBody(depthReferencePx)
                ).execute();

                if (response.isSuccessful() && response.body() != null) {
                    ReportResponse report = response.body();

                    // ── 6. Persist to Room ─────────────────────────────────────
                    String localId = UUID.randomUUID().toString();
                    // For Room, use top-view URI as primary; store dual indicator in severity
                    DetectionEntity entity = buildEntity(
                            localId, report, topViewUri, lat, lng, address,
                            0f, 0f, 0f, 0.01f, 0.01f, 640, 640, 0);
                    dao.insert(entity);

                    Log.i(TAG, "submitDualReport success: id=" + report.id);
                    callback.onSuccess(report, localId);

                } else {
                    String msg = parseErrorBody(response);
                    Log.e(TAG, "submitDualReport HTTP " + response.code() + ": " + msg);
                    callback.onError(msg, response.code());
                }

            } catch (IOException e) {
                Log.e(TAG, "submitDualReport network error", e);
                String msg = e.getMessage();
                if (msg != null && msg.contains("timeout"))
                    callback.onError("Connection timed out. Check server URL.", 0);
                else if (msg != null && msg.contains("Unable to resolve host"))
                    callback.onError("Cannot reach server. Check the URL in Settings.", 0);
                else
                    callback.onError("Network error: " + e.getMessage(), 0);
            } catch (Exception e) {
                Log.e(TAG, "submitDualReport unexpected error", e);
                callback.onError("Unexpected error: " + e.getMessage(), 0);
            }
        });
    }


    // ── Image compression ─────────────────────────────────────────────────────

    private byte[] compressImage(Uri uri) {
        try (InputStream is = ctx.getContentResolver().openInputStream(uri)) {
            if (is == null) return null;
            Bitmap bitmap = BitmapFactory.decodeStream(is);
            if (bitmap == null) return null;
            bitmap = scaleBitmap(bitmap);
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            bitmap.compress(Bitmap.CompressFormat.JPEG, JPEG_Q, out);
            return out.toByteArray();
        } catch (Exception e) {
            Log.e(TAG, "Image compress error", e);
            return null;
        }
    }

    private Bitmap scaleBitmap(Bitmap bmp) {
        int w = bmp.getWidth(), h = bmp.getHeight();
        int max = Math.max(w, h);
        if (max <= MAX_DIM) return bmp;
        float scale = (float) MAX_DIM / max;
        return Bitmap.createScaledBitmap(bmp, (int)(w * scale), (int)(h * scale), true);
    }

    // ── Reverse geocoding ─────────────────────────────────────────────────────

    private String reverseGeocode(double lat, double lng) {
        if (lat == 0 && lng == 0) return null;
        try {
            Geocoder geocoder = new Geocoder(ctx, Locale.getDefault());
            List<Address> list = geocoder.getFromLocation(lat, lng, 1);
            if (list != null && !list.isEmpty()) {
                Address addr = list.get(0);
                StringBuilder sb = new StringBuilder();
                for (int i = 0; i <= addr.getMaxAddressLineIndex(); i++) {
                    if (i > 0) sb.append(", ");
                    sb.append(addr.getAddressLine(i));
                }
                return sb.toString();
            }
        } catch (Exception e) {
            Log.w(TAG, "Geocoder failed: " + e.getMessage());
        }
        return null;
    }

    // ── Helpers ───────────────────────────────────────────────────────────────

    private List<MultipartBody.Part> extraParts(List<Uri> extraUris) throws IOException {
        List<MultipartBody.Part> parts = new ArrayList<>();
        if (extraUris == null) return parts;
        int index = 0;
        for (Uri uri : extraUris) {
            if (uri == null || parts.size() >= 3) continue;
            byte[] bytes = compressImage(uri);
            if (bytes == null) continue;
            RequestBody body = RequestBody.create(MediaType.parse("image/jpeg"), bytes);
            parts.add(MultipartBody.Part.createFormData("extra_images", "extra" + index + ".jpg", body));
            index++;
        }
        return parts;
    }

    /** Omit the form field when the user left it blank. */
    private RequestBody optionalBody(Object value) {
        if (value == null) return null;
        String text = String.valueOf(value).trim();
        if (text.isEmpty() || "null".equals(text)) return null;
        return toBody(text);
    }

    private RequestBody toBody(Object value) {
        return RequestBody.create(
                MediaType.parse("text/plain"),
                String.valueOf(value));
    }

    private String parseErrorBody(Response<?> r) {
        try {
            if (r.errorBody() != null) {
                String body = r.errorBody().string();
                if (body.contains("\"detail\"")) {
                    int s = body.indexOf("\"detail\"") + 10;
                    int e = body.indexOf("\"", s);
                    if (e > s) return body.substring(s, e);
                }
                return "Server error " + r.code() + ": " + body;
            }
        } catch (Exception ignored) { }
        return "Server error " + r.code();
    }

    private DetectionEntity buildEntity(
            String localId, ReportResponse r, Uri imageUri,
            double lat, double lng, String address,
            float confidence, float bboxX, float bboxY, float bboxW, float bboxH,
            int imgW, int imgH, long inferMs) {

        DetectionEntity e = new DetectionEntity();
        e.id              = localId;
        e.imageUri        = imageUri.toString();
        e.latitude        = lat;
        e.longitude       = lng;
        e.address         = address;
        e.confidence      = confidence;
        e.bboxX           = bboxX;
        e.bboxY           = bboxY;
        e.bboxWidth       = bboxW;
        e.bboxHeight      = bboxH;
        e.imageWidth      = imgW;
        e.imageHeight     = imgH;
        e.severity        = r.severity  != null ? r.severity  : "unknown";
        e.priority        = r.priority  != null ? r.priority  : "unknown";
        e.inferenceTimeMs = (int) inferMs;
        e.serverId        = r.id;
        e.serverImageUrl  = r.imageUrl;
        e.serverStatus    = r.status;
        e.complaintType   = r.complaintType != null ? r.complaintType : "POTHOLE";
        e.wasteCategory   = r.wasteCategory;
        e.wasteConfidence = r.wasteConfidence;
        e.submittedToServer = true;
        e.timestamp       = System.currentTimeMillis();
        return e;
    }
}
