package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

public class ForgotPasswordRequest {
    public String email;
    @SerializedName("new_password") public String newPassword;

    public ForgotPasswordRequest(String email, String newPassword) {
        this.email = email;
        this.newPassword = newPassword;
    }
}
