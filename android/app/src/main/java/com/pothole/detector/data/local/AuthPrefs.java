package com.pothole.detector.data.local;

import android.content.Context;
import android.content.SharedPreferences;

/**
 * Manages user/worker session data in SharedPreferences.
 * Stores JWT token, profile info, role, and worker-specific fields.
 *
 * Roles:
 *   "user"   → normal app user (goes to MainActivity)
 *   "worker" → field worker   (goes to WorkerActivity)
 *   "admin"  → admin (treated as user on mobile, web admin panel for admin tasks)
 */
public class AuthPrefs {

    private static final String PREFS_NAME       = "auth_prefs";
    private static final String KEY_TOKEN        = "jwt_token";
    private static final String KEY_NAME         = "user_name";
    private static final String KEY_EMAIL        = "user_email";
    private static final String KEY_PHONE        = "user_phone";
    private static final String KEY_USER_ID      = "user_id";
    private static final String KEY_ROLE         = "user_role";
    private static final String KEY_WORKER_ID    = "worker_id_str";   // e.g. WRK-001
    private static final String KEY_WORKER_TYPE  = "worker_type";     // POTHOLE / WASTE / ""
    private static final String KEY_WORKER_AREA  = "worker_area";
    private static final String KEY_WORKER_SPEC  = "worker_spec";
    private static final String KEY_FCM_TOKEN    = "fcm_token";       // Firebase Cloud Messaging token

    private final SharedPreferences prefs;

    public AuthPrefs(Context ctx) {
        prefs = ctx.getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    // ── Save (User / Admin) ───────────────────────────────────────────────────

    public void saveSession(String token, String userId, String name, String email, String phone) {
        prefs.edit()
                .putString(KEY_TOKEN,   token)
                .putString(KEY_USER_ID, userId)
                .putString(KEY_NAME,    name)
                .putString(KEY_EMAIL,   email)
                .putString(KEY_PHONE,   phone != null ? phone : "")
                .putString(KEY_ROLE,    "user")   // default role
                .putString(KEY_WORKER_ID, "")
                .apply();
    }

    /** Save session with explicit role (used for role-based routing). */
    public void saveSessionWithRole(String token, String entityId, String name,
                                    String email, String phone, String role) {
        prefs.edit()
                .putString(KEY_TOKEN,    token)
                .putString(KEY_USER_ID,  entityId)
                .putString(KEY_NAME,     name)
                .putString(KEY_EMAIL,    email)
                .putString(KEY_PHONE,    phone != null ? phone : "")
                .putString(KEY_ROLE,     role)
                .putString(KEY_WORKER_ID, "")
                .apply();
    }

    // ── Save (Worker) ─────────────────────────────────────────────────────────

    public void saveWorkerSession(String token, String workerId, String workerIdStr,
                                  String name, String email, String mobile) {
        saveWorkerSession(token, workerId, workerIdStr, name, email, mobile, "", "", "");
    }

    public void saveWorkerSession(String token, String workerId, String workerIdStr,
                                  String name, String email, String mobile,
                                  String workerType, String area, String specialization) {
        prefs.edit()
                .putString(KEY_TOKEN,       token)
                .putString(KEY_USER_ID,     workerId)      // DB UUID
                .putString(KEY_WORKER_ID,   workerIdStr)   // e.g. WRK-001
                .putString(KEY_NAME,        name)
                .putString(KEY_EMAIL,       email)
                .putString(KEY_PHONE,       mobile != null ? mobile : "")
                .putString(KEY_ROLE,        "worker")
                .putString(KEY_WORKER_TYPE, workerType != null ? workerType : "")
                .putString(KEY_WORKER_AREA, area != null ? area : "")
                .putString(KEY_WORKER_SPEC, specialization != null ? specialization : "")
                .apply();
    }

    // ── Read ──────────────────────────────────────────────────────────────────

    public String getToken()       { return prefs.getString(KEY_TOKEN,     null); }
    public String getUserId()      { return prefs.getString(KEY_USER_ID,   null); }
    public String getName()        { return prefs.getString(KEY_NAME,      ""); }
    public String getEmail()       { return prefs.getString(KEY_EMAIL,     ""); }
    public String getPhone()       { return prefs.getString(KEY_PHONE,     ""); }
    public String getRole()        { return prefs.getString(KEY_ROLE,      "user"); }
    public String getWorkerIdStr() { return prefs.getString(KEY_WORKER_ID, ""); }
    public String getWorkerType()  { return prefs.getString(KEY_WORKER_TYPE, ""); }
    public String getWorkerArea()  { return prefs.getString(KEY_WORKER_AREA, ""); }
    public String getWorkerSpecialization() { return prefs.getString(KEY_WORKER_SPEC, ""); }

    public String getWorkerTypeDisplayLabel() {
        return formatWorkerTypeLabel(getWorkerType());
    }

    public static String formatWorkerTypeLabel(String rawType) {
        if ("POTHOLE".equalsIgnoreCase(rawType)) {
            return "Pothole Worker / Road Maintenance";
        }
        if ("WASTE".equalsIgnoreCase(rawType)) {
            return "Waste Worker / Waste Management";
        }
        return "Unclassified (Pending Admin Setup)";
    }

    public boolean isLoggedIn()    { return getToken() != null; }
    public boolean isWorker()      { return "worker".equals(getRole()); }
    public boolean isAdmin()       { return "admin".equals(getRole()); }

    // ── FCM Device Token ──────────────────────────────────────────────────────

    public void saveFcmToken(String fcmToken) {
        prefs.edit().putString(KEY_FCM_TOKEN, fcmToken).apply();
    }

    public String getFcmToken() { return prefs.getString(KEY_FCM_TOKEN, null); }

    // ── Clear ─────────────────────────────────────────────────────────────────

    public void clear() { prefs.edit().clear().apply(); }
}
