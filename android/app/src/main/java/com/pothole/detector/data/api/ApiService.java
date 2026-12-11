package com.pothole.detector.data.api;

import okhttp3.MultipartBody;
import okhttp3.RequestBody;
import retrofit2.Call;
import retrofit2.http.*;
import java.util.List;
import java.util.Map;

public interface ApiService {

    // ── Auth: Register ────────────────────────────────────────────────────────
    @POST("api/v1/auth/register")
    @Headers("Content-Type: application/json")
    Call<UserProfile> register(@Body AuthRequest body);

    // ── Auth: Forgot password ─────────────────────────────────────────────────
    @POST("api/v1/auth/forgot-password")
    @Headers("Content-Type: application/json")
    Call<Void> forgotPassword(@Body ForgotPasswordRequest body);

    // ── Auth: Login (OAuth2 form) ─────────────────────────────────────────────
    @POST("api/v1/auth/login")
    @FormUrlEncoded
    Call<AuthResponse> login(
            @Field("username") String email,
            @Field("password") String password
    );

    // ── Auth: Logout (user) ───────────────────────────────────────────────────
    // Call BEFORE clearing token. Sets presence_status = OFFLINE on backend.
    @POST("api/v1/auth/logout")
    Call<Map<String, String>> logout(
            @Header("Authorization") String bearerToken
    );

    // ── Auth: Me ──────────────────────────────────────────────────────────────
    @GET("api/v1/auth/me")
    Call<UserProfile> me(@Header("Authorization") String bearerToken);

    // ── Worker: Login (OAuth2 form — accepts worker_id or email) ─────────────
    @POST("api/v1/auth/worker-login")
    @FormUrlEncoded
    Call<AuthResponse> workerLogin(
            @Field("username") String workerIdOrEmail,
            @Field("password") String password
    );

    // ── Worker: Logout ────────────────────────────────────────────────────────
    // Call BEFORE clearing token. Sets presence_status = OFFLINE on backend.
    @POST("api/v1/auth/worker-logout")
    Call<Map<String, String>> workerLogout(
            @Header("Authorization") String bearerToken
    );

    // ── Worker: Me ────────────────────────────────────────────────────────────
    @GET("api/v1/auth/worker-me")
    Call<WorkerProfile> workerMe(@Header("Authorization") String bearerToken);

    // ── Worker: GPS Location Update ───────────────────────────────────────────
    @POST("api/v1/workers/location")
    Call<WorkerLocationResponse> updateWorkerLocation(
            @Header("Authorization") String bearerToken,
            @Body WorkerLocationRequest body
    );

    // ── Presence: Heartbeat ───────────────────────────────────────────────────
    // Called every ~25 seconds while the app is active and the user is authenticated.
    // Backend records SERVER time as last_seen — never trusts client timestamps.
    // If no heartbeat for 60 seconds, backend marks entity OFFLINE.
    @POST("api/v1/presence/heartbeat")
    Call<HeartbeatResponse> heartbeat(
            @Header("Authorization") String bearerToken
    );

    // ── Presence: Me ──────────────────────────────────────────────────────────
    @GET("api/v1/presence/me")
    Call<PresenceMeResponse> presenceMe(
            @Header("Authorization") String bearerToken
    );

    // ── Worker: My Assignments ────────────────────────────────────────────────
    @GET("api/v1/assignments/my")
    Call<List<AssignmentResponse>> getMyAssignments(
            @Header("Authorization") String bearerToken
    );

    // ── Worker: Assignment Detail ─────────────────────────────────────────────
    @GET("api/v1/assignments/{id}/detail")
    Call<AssignmentDetailResponse> getAssignmentDetail(
            @Header("Authorization") String bearerToken,
            @Path("id") String assignmentId
    );

    // ── Worker: Start Work ────────────────────────────────────────────────────
    @PATCH("api/v1/assignments/{id}/start")
    Call<Map<String, String>> startWork(
            @Header("Authorization") String bearerToken,
            @Path("id") String assignmentId
    );

    // ── Worker: Complete Work (with after image) ──────────────────────────────
    @Multipart
    @POST("api/v1/assignments/{id}/complete")
    Call<Map<String, String>> completeWork(
            @Header("Authorization")  String bearerToken,
            @Path("id")               String assignmentId,
            @Part("completion_notes") RequestBody notes,
            @Part                     MultipartBody.Part afterImage
    );

    // ── Worker: Complete Work (text only, no image) ───────────────────────────
    @Multipart
    @POST("api/v1/assignments/{id}/complete")
    Call<Map<String, String>> completeWorkNoImage(
            @Header("Authorization")  String bearerToken,
            @Path("id")               String assignmentId,
            @Part("completion_notes") RequestBody notes
    );

    // ── Duplicate check (before submit) ───────────────────────────────────────
    @Multipart
    @POST("api/v1/reports/check-duplicate")
    Call<DuplicateCheckResponse> checkDuplicate(
            @Part MultipartBody.Part image,
            @Part("latitude")  RequestBody latitude,
            @Part("longitude") RequestBody longitude
    );

    @Multipart
    @POST("api/v1/reports/check-duplicate")
    Call<DuplicateCheckResponse> checkDuplicateWithType(
            @Part MultipartBody.Part image,
            @Part("latitude")       RequestBody latitude,
            @Part("longitude")      RequestBody longitude,
            @Part("complaint_type") RequestBody complaintType
    );

    // ── Waste classification inference (no complaint created) ─────────────────
    @Multipart
    @POST("api/v1/waste/predict")
    Call<WastePredictResponse> predictWaste(
            @Part MultipartBody.Part image
    );

    // ── Submit waste complaint ────────────────────────────────────────────────
    @Multipart
    @POST("api/v1/reports/")
    Call<ReportResponse> submitWasteReport(
            @Header("Authorization")           String bearerToken,
            @Part                              MultipartBody.Part image,
            @Part("latitude")                  RequestBody latitude,
            @Part("longitude")                 RequestBody longitude,
            @Part("address")                   RequestBody address,
            @Part("complaint_type")            RequestBody complaintType,
            @Part("waste_category")            RequestBody wasteCategory,
            @Part("waste_confidence")          RequestBody wasteConfidence,
            @Part("waste_probabilities")       RequestBody wasteProbabilities,
            @Part("waste_manual_override")     RequestBody wasteManualOverride,
            @Part("model_version")             RequestBody modelVersion,
            @Part("inference_time_ms")         RequestBody inferenceTimeMs,
            @Part("user_confirmed_submission") RequestBody userConfirmed
    );

    // ── Submit new report ─────────────────────────────────────────────────────
    @Multipart
    @POST("api/v1/reports/")
    Call<ReportResponse> submitReport(
            @Header("Authorization")            String bearerToken,
            @Part                               MultipartBody.Part image,
            @Part("latitude")                   RequestBody latitude,
            @Part("longitude")                  RequestBody longitude,
            @Part("address")                    RequestBody address,
            @Part("confidence")                 RequestBody confidence,
            @Part("bbox_x")                     RequestBody bboxX,
            @Part("bbox_y")                     RequestBody bboxY,
            @Part("bbox_width")                 RequestBody bboxWidth,
            @Part("bbox_height")                RequestBody bboxHeight,
            @Part("image_width")                RequestBody imageWidth,
            @Part("image_height")               RequestBody imageHeight,
            @Part("detected_at")                RequestBody detectedAt,
            @Part("model_version")              RequestBody modelVersion,
            @Part("inference_time_ms")          RequestBody inferenceTimeMs,
            @Part("user_confirmed_submission")  RequestBody userConfirmed
    );

    // ── List reports (paginated, no auth) ────────────────────────────────────
    @GET("api/v1/reports/")
    Call<PaginatedReportsResponse> getReports(
            @Query("page")      int page,
            @Query("page_size") int pageSize
    );

    // ── List reports with auth + optional filters (for profile stats) ─────────
    @GET("api/v1/reports/")
    Call<PaginatedReportsResponse> listReports(
            @Header("Authorization") String bearerToken,
            @Query("severity")       String severity,
            @Query("status")         String status,
            @Query("priority")       String priority,
            @Query("page")           int page,
            @Query("page_size")      int pageSize
    );

    // ── Single report detail ──────────────────────────────────────────────────
    @GET("api/v1/reports/{id}")
    Call<ReportResponse> getReport(@Path("id") String id);

    // ── Map markers (lightweight) ─────────────────────────────────────────────
    @GET("api/v1/reports/map")
    Call<List<MapMarkerResponse>> getMapMarkers(
            @Query("severity") String severity,
            @Query("status")   String status
    );

    // ── Notifications: List ───────────────────────────────────────────────────
    @GET("api/v1/notifications/")
    Call<List<NotificationResponse>> getNotifications(
            @Header("Authorization") String bearerToken,
            @Query("skip")         int skip,
            @Query("limit")        int limit,
            @Query("unread_only")  boolean unreadOnly
    );

    // ── Notifications: Unread count ───────────────────────────────────────────
    @GET("api/v1/notifications/unread-count")
    Call<UnreadCountResponse> getUnreadCount(
            @Header("Authorization") String bearerToken
    );

    // ── Notifications: Mark one as read ───────────────────────────────────────
    @PATCH("api/v1/notifications/{id}/read")
    Call<NotificationResponse> markNotificationRead(
            @Header("Authorization") String bearerToken,
            @Path("id") String notificationId
    );

    // ── Notifications: Mark all as read ──────────────────────────────────────
    @PATCH("api/v1/notifications/read-all")
    Call<Map<String, Object>> markAllNotificationsRead(
            @Header("Authorization") String bearerToken
    );

    // ── Notifications: Delete one ─────────────────────────────────────────────
    @DELETE("api/v1/notifications/{id}")
    Call<Void> deleteNotification(
            @Header("Authorization") String bearerToken,
            @Path("id") String notificationId
    );

    // ── Device token: Register FCM token ─────────────────────────────────────
    @DELETE("api/v1/notifications/device-token")
    Call<Map<String, String>> unregisterDeviceToken(
            @Header("Authorization") String bearerToken,
            @Query("device_token") String deviceToken
    );

    @POST("api/v1/notifications/device-token")
    @Headers("Content-Type: application/json")
    Call<Map<String, String>> registerDeviceToken(
            @Header("Authorization") String bearerToken,
            @Body DeviceTokenRequest body
    );

    // ── Dual-view: Analyze both photos (NO complaint created) ─────────────────
    // Submit top-view + side-view images for YOLO inference and severity assessment.
    // Call this BEFORE submitDualReport to show the user the result and confirm.
    @Multipart
    @POST("api/v1/reports/analyze-dual")
    Call<DualAnalysisResponse> analyzeDual(
            @Part MultipartBody.Part topViewImage,
            @Part MultipartBody.Part sideViewImage,
            @Part List<MultipartBody.Part> extraImages,
            @Part("latitude")  RequestBody latitude,
            @Part("longitude") RequestBody longitude,
            @Part("road_type") RequestBody roadType,
            @Part("traffic_importance") RequestBody trafficImportance,
            @Part("reference_length_cm") RequestBody referenceLengthCm,
            @Part("reference_length_px") RequestBody referenceLengthPx,
            @Part("pixels_per_cm") RequestBody pixelsPerCm,
            @Part("depth_reference_cm") RequestBody depthReferenceCm,
            @Part("depth_reference_px") RequestBody depthReferencePx
    );

    // ── Dual-view: Submit authenticated dual report ────────────────────────────
    @Multipart
    @POST("api/v1/reports/submit-dual")
    Call<ReportResponse> submitDualReport(
            @Header("Authorization")           String bearerToken,
            @Part                              MultipartBody.Part topViewImage,
            @Part                              MultipartBody.Part sideViewImage,
            @Part("latitude")                  RequestBody latitude,
            @Part("longitude")                 RequestBody longitude,
            @Part("address")                   RequestBody address,
            @Part("user_confirmed_submission") RequestBody userConfirmed,
            @Part List<MultipartBody.Part>     extraImages,
            @Part("road_type") RequestBody roadType,
            @Part("traffic_importance") RequestBody trafficImportance,
            @Part("reference_length_cm") RequestBody referenceLengthCm,
            @Part("reference_length_px") RequestBody referenceLengthPx,
            @Part("pixels_per_cm") RequestBody pixelsPerCm,
            @Part("depth_reference_cm") RequestBody depthReferenceCm,
            @Part("depth_reference_px") RequestBody depthReferencePx
    );

    // ── SmartCity AI Assistant (Groq Chatbot) ─────────────────────────────────
    @POST("api/v1/chatbot/chat")
    Call<ChatResponse> chatWithAssistant(
            @Header("Authorization") String bearerToken,
            @Body ChatRequest request
    );

    // ── Health check ──────────────────────────────────────────────────────────
    @GET("health")
    Call<HealthResponse> healthCheck();
}
