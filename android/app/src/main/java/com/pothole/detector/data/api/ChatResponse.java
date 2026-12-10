package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

/**
 * Response body from POST /api/v1/chatbot/chat (both success and structured error responses).
 */
public class ChatResponse {

    @SerializedName("reply")
    public String reply;

    @SerializedName("success")
    public boolean success;

    @SerializedName("role")
    public String role;

    @SerializedName("model")
    public String model;

    @SerializedName("error_code")
    public String errorCode;

    @SerializedName("detail")
    public String detail;
}
