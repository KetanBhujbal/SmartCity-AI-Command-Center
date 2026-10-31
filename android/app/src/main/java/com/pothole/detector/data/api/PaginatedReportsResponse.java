package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.List;

public class PaginatedReportsResponse {
    public int total, page, pages;
    @SerializedName("page_size") public int pageSize;
    public List<ReportResponse> items;
}
