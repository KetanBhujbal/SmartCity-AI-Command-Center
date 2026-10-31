package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/** User profile returned by /auth/me and /auth/register */
public class UserProfile {
    public String id;
    public String email;
    @SerializedName("full_name") public String fullName;
    public String phone;
    public String role;
    @SerializedName("is_active") public boolean isActive;
    @SerializedName("created_at") public String createdAt;
}
