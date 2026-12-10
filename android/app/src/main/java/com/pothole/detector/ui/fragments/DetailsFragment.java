package com.pothole.detector.ui.fragments;

import android.graphics.Bitmap;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.*;
import android.widget.ImageView;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import com.bumptech.glide.Glide;
import com.bumptech.glide.request.target.CustomTarget;
import com.bumptech.glide.request.transition.Transition;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.local.AppDatabase;
import com.pothole.detector.data.local.DetectionEntity;
import com.pothole.detector.databinding.FragmentDetailsBinding;
import dagger.hilt.android.AndroidEntryPoint;
import java.text.SimpleDateFormat;
import java.util.Collections;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.Executors;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Phase 6 + Status Sync — Detail view for a pothole report.
 *
 * Resolution order:
 *  1. Local Room DB by primary key (fast, from History navigation)
 *  2. Local Room DB by serverId   (submitted from this device, from Map navigation)
 *  3. API GET /reports/{id}       (any server report, from Map marker)
 *
 * If a local entity with a serverId is found, the status is ALWAYS
 * re-fetched from the API in the background so admin updates are reflected.
 */
@AndroidEntryPoint
public class DetailsFragment extends Fragment {

    @Inject AppDatabase db;
    @Inject ApiService  apiService;
    private FragmentDetailsBinding binding;
    private boolean localImageLoaded = false;
    private boolean currentIsWaste = false;

    private static final SimpleDateFormat SDF =
            new SimpleDateFormat("dd MMM yyyy  HH:mm:ss", Locale.US);

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentDetailsBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        String id = null;
        if (getArguments() != null) {
            id = getArguments().getString("report_id");
            if (id == null || id.isEmpty()) id = getArguments().getString("detectionId");
        }
        if (id == null || id.isEmpty()) return;

        final String reportId = id;

        Executors.newSingleThreadExecutor().submit(() -> {
            // 1. Local primary key
            DetectionEntity e = db.detectionDao().getById(reportId);

            // 2. Match by server UUID
            if (e == null) e = db.detectionDao().getByServerId(reportId);

            if (e != null) {
                final DetectionEntity entity = e;
                new Handler(Looper.getMainLooper()).post(() -> {
                    if (isAdded() && binding != null) bindEntity(entity);
                });

                // Always sync latest status from server if this report was submitted
                if (entity.submittedToServer && entity.serverId != null && !entity.serverId.isEmpty()) {
                    syncStatusFromServer(entity.serverId);
                }
            } else {
                // 3. Fetch full report from server API
                fetchFromApi(reportId);
            }
        });
    }

    // ── Bind local Room entity ──────────────────────────────────────────────

    private void bindEntity(DetectionEntity e) {
        boolean isWaste = "WASTE".equalsIgnoreCase(e.complaintType);
        currentIsWaste = isWaste;
        Uri localUri = safeParseUri(e.imageUri);
        String fallbackUrl = resolveServerUrl(e.serverImageUrl);

        if (isWaste) {
            ViewGroup.LayoutParams lp = binding.imgDetail.getLayoutParams();
            lp.width = ViewGroup.LayoutParams.MATCH_PARENT;
            lp.height = (int) (260 * getResources().getDisplayMetrics().density);
            binding.imgDetail.setLayoutParams(lp);
            binding.imgDetail.setScaleType(ImageView.ScaleType.CENTER_CROP);
            binding.imgDetail.setVisibility(View.VISIBLE);
            binding.bboxOverlay.setVisibility(View.GONE);
            if (canReadUri(localUri)) {
                localImageLoaded = true;
                Glide.with(this).load(localUri).centerCrop().into(binding.imgDetail);
            } else if (fallbackUrl != null) {
                localImageLoaded = true;
                Glide.with(this).load(fallbackUrl).centerCrop().into(binding.imgDetail);
            } else {
                localImageLoaded = false;
            }

            binding.tvDetailsHeading.setText("Waste Complaint Details");
            binding.tvTypeBadge.setVisibility(View.VISIBLE);
            binding.tvTypeBadge.setText("WASTE");
            binding.rowWasteCategory.setVisibility(View.VISIBLE);
            binding.tvWasteCategory.setText(e.wasteCategory != null ? e.wasteCategory : "—");
            binding.rowManualSelection.setVisibility(View.VISIBLE);
            binding.tvManualSelection.setText(
                    e.isManualWasteSelection ? "Manually selected / corrected" : "AI predicted");

            float conf = e.wasteConfidence != null ? e.wasteConfidence : e.confidence;
            binding.tvConfidence.setText(conf > 0f
                    ? String.format(Locale.US, "%.1f%%", conf * 100f) : "—");
            binding.tvInference.setText(e.inferenceTimeMs > 0
                    ? e.inferenceTimeMs + " ms" : "waste_mobilenetv2_h5");
        } else {
            binding.imgDetail.setVisibility(View.GONE);
            binding.bboxOverlay.setVisibility(View.VISIBLE);
            localImageLoaded = localUri != null && binding.bboxOverlay.setImageUri(localUri, requireContext());
            if (!localImageLoaded && fallbackUrl != null) {
                loadBitmapIntoOverlay(fallbackUrl);
            }

            com.pothole.detector.data.detector.BoundingBox box =
                    new com.pothole.detector.data.detector.BoundingBox(
                            e.bboxX, e.bboxY,
                            e.bboxX + e.bboxWidth, e.bboxY + e.bboxHeight,
                            e.confidence, "pothole");
            com.pothole.detector.data.detector.DetectionResult result =
                    new com.pothole.detector.data.detector.DetectionResult(
                            Collections.singletonList(box),
                            e.inferenceTimeMs, e.imageWidth, e.imageHeight, e.isPlaceholder);
            binding.bboxOverlay.setDetectionResult(result);

            binding.tvDetailsHeading.setText("Detection Details");
            binding.tvTypeBadge.setVisibility(View.GONE);
            binding.rowWasteCategory.setVisibility(View.GONE);
            binding.rowManualSelection.setVisibility(View.GONE);
            binding.tvConfidence.setText(String.format(Locale.US, "%.1f%%", e.confidence * 100));
            binding.tvInference.setText(e.inferenceTimeMs + " ms");
        }

        binding.tvSeverity.setText(capitalise(e.severity));
        binding.tvPriority.setText(capitalise(e.priority));
        binding.tvLocation.setText(String.format(Locale.US, "%.6f, %.6f", e.latitude, e.longitude));
        binding.tvDate.setText(SDF.format(new Date(e.timestamp)));

        // Show cached server status if available, otherwise show submission state
        if (e.submittedToServer && e.serverId != null) {
            String cachedStatus = (e.serverStatus != null && !e.serverStatus.isEmpty())
                    ? e.serverStatus : "pending";
            binding.tvSubmitted.setText(
                    "✅ Submitted · Status: " + capitalise(cachedStatus)
                    + "\n🔄 Syncing latest…\nID: " + e.serverId);
        } else {
            binding.tvSubmitted.setText("⏳ Not yet submitted");
        }
    }

    // ── Sync only the status from API (called after binding local entity) ────

    private void syncStatusFromServer(String serverId) {
        if (!isAdded()) return;

        apiService.getReport(serverId).enqueue(new Callback<ReportResponse>() {
            @Override
            public void onResponse(@NonNull Call<ReportResponse> c,
                                   @NonNull Response<ReportResponse> r) {
                if (!isAdded() || binding == null) return;
                if (r.isSuccessful() && r.body() != null) {
                    String status = r.body().status != null ? r.body().status : "pending";

                    // Persist to Room so it's available offline next time
                    Executors.newSingleThreadExecutor().submit(() ->
                            db.detectionDao().updateServerStatus(serverId, status));

                    // Update UI
                    String serverUrl = resolveServerUrl(r.body().imageUrl);
                    new Handler(Looper.getMainLooper()).post(() -> {
                        if (isAdded() && binding != null) {
                            binding.tvSubmitted.setText(
                                    "✅ Submitted · Status: " + capitalise(status)
                                    + "\nID: " + serverId);
                            if (!localImageLoaded && serverUrl != null) {
                                if (currentIsWaste) {
                                    localImageLoaded = true;
                                    Glide.with(DetailsFragment.this)
                                            .load(serverUrl).centerCrop().into(binding.imgDetail);
                                } else {
                                    loadBitmapIntoOverlay(serverUrl);
                                }
                            }
                        }
                    });
                }
            }

            @Override
            public void onFailure(@NonNull Call<ReportResponse> c, @NonNull Throwable t) {
                // Silently ignore — cached status is already shown
            }
        });
    }

    // ── Fetch full report from server API (no local entry found) ─────────────

    private void fetchFromApi(String reportId) {
        if (!isAdded()) return;

        apiService.getReport(reportId).enqueue(new Callback<ReportResponse>() {
            @Override
            public void onResponse(@NonNull Call<ReportResponse> c,
                                   @NonNull Response<ReportResponse> r) {
                if (!isAdded() || binding == null) return;
                new Handler(Looper.getMainLooper()).post(() -> {
                    if (r.isSuccessful() && r.body() != null) {
                        bindApiResponse(r.body());
                    } else {
                        Toast.makeText(requireContext(), "Report not found", Toast.LENGTH_SHORT).show();
                    }
                });
            }

            @Override
            public void onFailure(@NonNull Call<ReportResponse> c, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                new Handler(Looper.getMainLooper()).post(() ->
                        Toast.makeText(requireContext(),
                                "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show());
            }
        });
    }

    // ── Bind full API response (no local entity) ─────────────────────────────

    private void bindApiResponse(ReportResponse r) {
        String photo = r.imageUrl != null && !r.imageUrl.isEmpty() ? r.imageUrl : r.topViewImagePath;
        if (photo != null && !photo.isEmpty()) {
            String url = photo.startsWith("http") ? photo : resolveImage(photo);
            ViewGroup.LayoutParams lp = binding.imgDetail.getLayoutParams();
            lp.width = ViewGroup.LayoutParams.MATCH_PARENT;
            lp.height = (int) (260 * getResources().getDisplayMetrics().density);
            binding.imgDetail.setLayoutParams(lp);
            binding.imgDetail.setScaleType(ImageView.ScaleType.CENTER_CROP);
            binding.imgDetail.setVisibility(View.VISIBLE);
            binding.bboxOverlay.setVisibility(View.GONE);
            Glide.with(this).load(url).centerCrop().into(binding.imgDetail);
        }

        boolean isWaste = "WASTE".equalsIgnoreCase(r.complaintType);
        if (isWaste) {
            binding.tvDetailsHeading.setText("Waste Complaint Details");
            binding.tvTypeBadge.setVisibility(View.VISIBLE);
            binding.tvTypeBadge.setText("WASTE");
            binding.rowWasteCategory.setVisibility(View.VISIBLE);
            binding.tvWasteCategory.setText(r.wasteCategory != null ? r.wasteCategory : "—");
            binding.rowManualSelection.setVisibility(View.VISIBLE);
            binding.tvManualSelection.setText(
                    Boolean.TRUE.equals(r.wasteManualOverride)
                            ? "Manually selected / corrected"
                            : "AI predicted");
        } else {
            binding.tvDetailsHeading.setText("Detection Details");
            binding.tvTypeBadge.setVisibility(View.GONE);
            binding.rowWasteCategory.setVisibility(View.GONE);
            binding.rowManualSelection.setVisibility(View.GONE);
        }

        String severity = r.combinedSeverity != null && !r.combinedSeverity.isEmpty()
                ? r.combinedSeverity : r.severity;
        String priority = r.priorityCategory != null && !r.priorityCategory.isEmpty()
                ? r.priorityCategory : r.priority;
        float conf = (isWaste && r.wasteConfidence != null) ? r.wasteConfidence : r.confidence;
        binding.tvSeverity.setText(capitalise(severity));
        binding.tvPriority.setText(capitalise(priority));
        binding.tvConfidence.setText(String.format(Locale.US, "%.1f%%", conf * 100));
        binding.tvLocation.setText(String.format(Locale.US, "%.6f, %.6f", r.latitude, r.longitude));
        binding.tvDate.setText(r.detectedAt != null ? r.detectedAt : (r.createdAt != null ? r.createdAt : "—"));
        binding.tvInference.setText("(server record)");
        String status = capitalise(r.status != null ? r.status : "pending");
        String server = "Status: " + status;
        if (r.assignment != null) {
            String worker = r.assignment.workerName != null && !r.assignment.workerName.isEmpty()
                    ? r.assignment.workerName
                    : r.assignment.workerId;
            if (worker != null && !worker.isEmpty()) {
                server = "Assigned to " + worker + "\nStatus: " + status;
            }
        }
        binding.tvSubmitted.setText(server);
    }

    @Nullable
    private Uri safeParseUri(@Nullable String raw) {
        if (raw == null || raw.isEmpty()) return null;
        try {
            return Uri.parse(raw);
        } catch (Exception e) {
            return null;
        }
    }

    private boolean canReadUri(@Nullable Uri uri) {
        if (uri == null || !isAdded()) return false;
        try (java.io.InputStream is = requireContext().getContentResolver().openInputStream(uri)) {
            return is != null;
        } catch (Exception e) {
            return false;
        }
    }

    @Nullable
    private String resolveServerUrl(@Nullable String path) {
        if (path == null || path.isEmpty() || !isAdded()) return null;
        return path.startsWith("http") ? path : resolveImage(path);
    }

    private void loadBitmapIntoOverlay(String url) {
        if (!isAdded() || binding == null) return;
        Glide.with(this)
                .asBitmap()
                .load(url)
                .into(new CustomTarget<Bitmap>() {
                    @Override
                    public void onResourceReady(@NonNull Bitmap resource,
                                                @Nullable Transition<? super Bitmap> transition) {
                        if (!isAdded() || binding == null) return;
                        localImageLoaded = true;
                        binding.bboxOverlay.setImageBitmap(resource);
                    }

                    @Override
                    public void onLoadCleared(@Nullable Drawable placeholder) {
                    }
                });
    }

    private String resolveImage(String path) {
        String base = new com.pothole.detector.data.api.ApiConfig(requireContext()).getBaseUrl();
        if (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        if (!path.startsWith("/")) path = "/" + path;
        return base + path;
    }

    private String capitalise(String s) {
        if (s == null || s.isEmpty()) return s != null ? s : "—";
        return Character.toUpperCase(s.charAt(0)) + s.substring(1).replace("_", " ");
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
