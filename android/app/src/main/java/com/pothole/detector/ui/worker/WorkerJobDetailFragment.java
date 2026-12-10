package com.pothole.detector.ui.worker;

import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.LayoutInflater;
import java.io.ByteArrayOutputStream;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import com.bumptech.glide.Glide;
import com.pothole.detector.data.api.ApiConfig;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.AssignmentDetailResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentWorkerJobDetailBinding;
import dagger.hilt.android.AndroidEntryPoint;
import java.io.InputStream;
import java.util.Map;
import javax.inject.Inject;
import okhttp3.MediaType;
import okhttp3.MultipartBody;
import okhttp3.RequestBody;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Shows full details of a single worker assignment and allows status transitions:
 *   ASSIGNED → (Start Work) → IN_PROGRESS → (Complete) → COMPLETED_BY_WORKER
 *
 * If the admin rejected and rework is needed, the rejection reason is shown.
 */
@AndroidEntryPoint
public class WorkerJobDetailFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentWorkerJobDetailBinding binding;
    private AuthPrefs prefs;
    private String assignmentId;
    private AssignmentDetailResponse currentDetail;
    private Uri selectedAfterImageUri;

    private final ActivityResultLauncher<String> imagePicker =
            registerForActivityResult(new ActivityResultContracts.GetContent(), uri -> {
                if (uri != null) {
                    selectedAfterImageUri = uri;
                    binding.ivAfterPreview.setVisibility(View.VISIBLE);
                    Glide.with(this).load(uri).into(binding.ivAfterPreview);
                }
            });

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentWorkerJobDetailBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        prefs = new AuthPrefs(requireContext());

        // Get assignment ID from nav args
        if (getArguments() != null) {
            assignmentId = getArguments().getString("assignmentId", "");
        }

        if (assignmentId == null || assignmentId.isEmpty()) {
            Toast.makeText(requireContext(), "Invalid assignment", Toast.LENGTH_SHORT).show();
            return;
        }

        binding.btnSelectAfterImage.setOnClickListener(x ->
                imagePicker.launch("image/*"));

        binding.btnCompleteWork.setOnClickListener(x -> submitCompletion());

        loadDetail();
    }

    private void loadDetail() {
        binding.progressBar.setVisibility(View.VISIBLE);
        apiService.getAssignmentDetail("Bearer " + prefs.getToken(), assignmentId)
                .enqueue(new Callback<AssignmentDetailResponse>() {
            @Override
            public void onResponse(@NonNull Call<AssignmentDetailResponse> call,
                                   @NonNull Response<AssignmentDetailResponse> response) {
                if (!isAdded() || binding == null) return;
                binding.progressBar.setVisibility(View.GONE);
                if (response.isSuccessful() && response.body() != null) {
                    currentDetail = response.body();
                    populateUI(currentDetail);
                } else {
                    Toast.makeText(requireContext(), "Failed to load assignment details", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onFailure(@NonNull Call<AssignmentDetailResponse> call, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.progressBar.setVisibility(View.GONE);
                Toast.makeText(requireContext(), "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void populateUI(AssignmentDetailResponse detail) {
        AssignmentDetailResponse.DetailReport report = detail.report;

        if (report != null) {
            // Load pothole image
            if (report.imageUrl != null && !report.imageUrl.isEmpty()) {
                Glide.with(this).load(resolveImage(report.imageUrl)).into(binding.ivPotholeImage);
            }
            if (report.sideViewImageUrl != null && !report.sideViewImageUrl.isEmpty()) {
                binding.ivSideImage.setVisibility(View.VISIBLE);
                Glide.with(this).load(resolveImage(report.sideViewImageUrl)).into(binding.ivSideImage);
            } else {
                binding.ivSideImage.setVisibility(View.GONE);
            }
            if (report.measurementSummary != null && !report.measurementSummary.isEmpty()) {
                binding.tvDetailMeasurements.setText(report.measurementSummary);
            }

            // Address
            String addr = (report.address != null && !report.address.isEmpty())
                    ? "📍 " + report.address
                    : String.format("📍 %.5f, %.5f", report.latitude, report.longitude);
            binding.tvDetailAddress.setText(addr);

            boolean isWaste = "WASTE".equalsIgnoreCase(report.complaintType);
            if (isWaste) {
                binding.tvDetailHeading.setText("🗑 Waste Complaint Details");
                binding.tvDetailComplaintType.setVisibility(View.VISIBLE);
                binding.tvDetailComplaintType.setText("WASTE");
                binding.tvDetailWasteCategory.setVisibility(View.VISIBLE);
                binding.tvDetailWasteCategory.setText("Category: "
                        + (report.wasteCategory != null && !report.wasteCategory.isEmpty()
                        ? report.wasteCategory : "Unknown"));
            } else {
                binding.tvDetailHeading.setText("📄 Complaint Details");
                binding.tvDetailComplaintType.setVisibility(View.GONE);
                binding.tvDetailWasteCategory.setVisibility(View.GONE);
            }

            // Severity & Priority
            String sev = report.severity != null ? report.severity.toUpperCase() : "—";
            String pri = report.priority != null ? report.priority.toUpperCase() : "—";
            binding.tvDetailSeverity.setText("Severity: " + sev);
            binding.tvDetailPriority.setText("Priority: " + pri);

            // Confidence
            double conf = (isWaste && report.wasteConfidence != null)
                    ? report.wasteConfidence : report.confidence;
            binding.tvDetailConfidence.setText(
                    String.format("AI Confidence: %.1f%%", conf * 100));

            // Google Maps button
            double lat = report.latitude, lng = report.longitude;
            binding.btnOpenMaps.setOnClickListener(x -> {
                Uri mapsUri = Uri.parse(
                        "https://www.google.com/maps/dir/?api=1&destination=" + lat + "," + lng);
                startActivity(new Intent(Intent.ACTION_VIEW, mapsUri));
            });
        }

        // Assigned date
        String assignedAt = detail.assignedAt != null
                ? "Assigned: " + detail.assignedAt.substring(0, Math.min(10, detail.assignedAt.length()))
                : "";
        binding.tvDetailAssignedAt.setText(assignedAt);

        // Show/hide UI based on status
        String status = detail.status != null ? detail.status : "";

        switch (status) {
            case "assigned":
                binding.btnStartWork.setVisibility(View.VISIBLE);
                binding.layoutComplete.setVisibility(View.GONE);
                binding.layoutCompletedState.setVisibility(View.GONE);
                binding.btnStartWork.setOnClickListener(x -> startWork());
                break;

            case "in_progress":
                binding.btnStartWork.setVisibility(View.GONE);
                binding.layoutComplete.setVisibility(View.VISIBLE);
                binding.layoutCompletedState.setVisibility(View.GONE);
                break;

            case "completed_by_worker":
                binding.btnStartWork.setVisibility(View.GONE);
                binding.layoutComplete.setVisibility(View.GONE);
                binding.layoutCompletedState.setVisibility(View.VISIBLE);
                break;

            default:
                binding.btnStartWork.setVisibility(View.GONE);
                binding.layoutComplete.setVisibility(View.GONE);
                binding.layoutCompletedState.setVisibility(View.GONE);
                break;
        }

        // Show rejection reason if rework is needed
        if (detail.rejectionReason != null && !detail.rejectionReason.isEmpty()
                && "in_progress".equals(status)) {
            binding.layoutRejection.setVisibility(View.VISIBLE);
            binding.tvRejectionReason.setText(detail.rejectionReason);
        } else {
            binding.layoutRejection.setVisibility(View.GONE);
        }
    }

    private void startWork() {
        binding.btnStartWork.setEnabled(false);
        binding.btnStartWork.setText("Starting…");
        apiService.startWork("Bearer " + prefs.getToken(), assignmentId)
                .enqueue(new Callback<Map<String, String>>() {
            @Override
            public void onResponse(@NonNull Call<Map<String, String>> call,
                                   @NonNull Response<Map<String, String>> response) {
                if (!isAdded() || binding == null) return;
                if (response.isSuccessful()) {
                    Toast.makeText(requireContext(), "Work started! ▶", Toast.LENGTH_SHORT).show();
                    loadDetail(); // Refresh UI
                } else {
                    binding.btnStartWork.setEnabled(true);
                    binding.btnStartWork.setText("▶ Start Work");
                    Toast.makeText(requireContext(), "Failed to start work", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onFailure(@NonNull Call<Map<String, String>> call, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.btnStartWork.setEnabled(true);
                binding.btnStartWork.setText("▶ Start Work");
                Toast.makeText(requireContext(), "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void submitCompletion() {
        String notes = binding.etCompletionNotes.getText().toString().trim();
        RequestBody notesBody = RequestBody.create(
                notes.isEmpty() ? " " : notes,
                MediaType.parse("text/plain"));

        binding.btnCompleteWork.setEnabled(false);
        binding.btnCompleteWork.setText("Submitting…");

        if (selectedAfterImageUri != null) {
            // Upload with image
            try {
                InputStream is = requireContext().getContentResolver()
                        .openInputStream(selectedAfterImageUri);
                byte[] bytes = new byte[0];
                if (is != null) {
                    ByteArrayOutputStream buf = new ByteArrayOutputStream();
                    byte[] tmp = new byte[8192];
                    int read;
                    while ((read = is.read(tmp)) != -1) buf.write(tmp, 0, read);
                    bytes = buf.toByteArray();
                    is.close();
                }

                RequestBody imageBody = RequestBody.create(bytes, MediaType.parse("image/jpeg"));
                MultipartBody.Part imagePart = MultipartBody.Part.createFormData(
                        "after_image", "after_repair.jpg", imageBody);

                apiService.completeWork("Bearer " + prefs.getToken(), assignmentId, notesBody, imagePart)
                        .enqueue(completionCallback());
            } catch (Exception e) {
                // Fallback — upload without image
                submitWithoutImage(notesBody);
            }
        } else {
            submitWithoutImage(notesBody);
        }
    }

    private String resolveImage(String path) {
        if (path == null || path.isEmpty() || path.startsWith("http")) return path;
        String base = new ApiConfig(requireContext()).getBaseUrl();
        if (base.endsWith("/")) base = base.substring(0, base.length() - 1);
        if (!path.startsWith("/")) path = "/" + path;
        return base + path;
    }

    private void submitWithoutImage(RequestBody notesBody) {
        apiService.completeWorkNoImage("Bearer " + prefs.getToken(), assignmentId, notesBody)
                .enqueue(completionCallback());
    }

    private Callback<Map<String, String>> completionCallback() {
        return new Callback<Map<String, String>>() {
            @Override
            public void onResponse(@NonNull Call<Map<String, String>> call,
                                   @NonNull Response<Map<String, String>> response) {
                if (!isAdded() || binding == null) return;
                if (response.isSuccessful()) {
                    Toast.makeText(requireContext(),
                            "✅ Marked as completed. Awaiting admin verification.",
                            Toast.LENGTH_LONG).show();
                    loadDetail(); // Refresh UI to show completed state
                } else {
                    binding.btnCompleteWork.setEnabled(true);
                    binding.btnCompleteWork.setText("✔ Submit Completion");
                    Toast.makeText(requireContext(), "Failed to submit completion", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onFailure(@NonNull Call<Map<String, String>> call, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.btnCompleteWork.setEnabled(true);
                binding.btnCompleteWork.setText("✔ Submit Completion");
                Toast.makeText(requireContext(), "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show();
            }
        };
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
