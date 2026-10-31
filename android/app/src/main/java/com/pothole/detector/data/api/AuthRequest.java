package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

public class AuthRequest {
    public String email;
    public String password;
    @SerializedName("full_name") public String fullName;
    public String phone;

    public AuthRequest(String email, String password) {
        this.email = email;
        this.password = password;
    }

    public AuthRequest(String email, String password, String fullName, String phone) {
        this.email = email;
        this.password = password;
        this.fullName = fullName;
        this.phone = phone;
    }
}
