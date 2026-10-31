package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;

public class DeviceTokenRequest {
    @SerializedName("device_token") public String deviceToken;
    @SerializedName("device_type")  public String deviceType;
    @SerializedName("app_type")     public String appType;

    public DeviceTokenRequest(String deviceToken, String deviceType, String appType) {
        this.deviceToken = deviceToken;
        this.deviceType  = deviceType;
        this.appType     = appType;
    }
}
