package com.pothole.detector.ui.fragments;

import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.widget.ImageView;
import android.widget.TextView;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.app.AlertDialog;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import com.bumptech.glide.Glide;
import com.pothole.detector.data.api.DuplicateCheckResponse;
import com.pothole.detector.data.api.NetworkResult;
import com.pothole.detector.data.api.ReportResponse;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.data.detector.BoundingBox;
import com.pothole.detector.data.detector.DetectionResult;
import com.pothole.detector.databinding.FragmentResultBinding;
import com.pothole.detector.ui.DetectionViewModel;
import com.pothole.detector.ui.LocationViewModel;
import com.pothole.detector.ui.SubmitViewModel;
import dagger.hilt.android.AndroidEntryPoint;

/**
 * Result screen — shows AI detection output and handles the submit flow.
 *
 * NEW BEHAVIOUR:
 *   1. When the user taps "Submit Report":
 *      a. Run duplicate check (POST /check-duplicate)
 *      b. If possible duplicate → show AlertDialog with details
 *         • Cancel → do nothing, user stays on screen
 *         • Submit Anyway → submit with userConfirmed=true
 *      c. If no duplicate → submit directly
 *
 *   2. GPS is read from LocationViewModel (activity-scoped, pre-captured on HomeFragment).
 */
@AndroidEntryPoint
public class ResultFragment extends Fragment {

    private FragmentResultBinding binding;
    private DetectionViewModel    detectionVm;
    private SubmitViewModel       submitVm;
    private LocationViewModel     locationVm;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentResultBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        detectionVm = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        submitVm    = new ViewModelProvider(this).get(SubmitViewModel.class);
        locationVm  = new ViewModelProvider(requireActivity()).get(LocationViewModel.class);

        detectionVm.detectionResult.observe(getViewLifecycleOwner(), this::renderResult);
        submitVm.submitState.observe(getViewLifecycleOwner(), this::handleSubmitState);
        submitVm.duplicateState.observe(getViewLifecycleOwner(), this::handleDuplicateState);

        binding.btnBack.setOnClickListener(__ -> goHome());
        binding.btnDone.setOnClickListener(__ -> goHome());

        // ── Submit button ──────────────────────────────────────────────────────
        binding.btnSubmit.setOnClickListener(__ -> {
            Uri imageUri = detectionVm.getImageUri();
            if (imageUri == null) {
                Toast.makeText(getContext(), "No image to submit", Toast.LENGTH_SHORT).show();
                return;
            }

            // Check GPS
            if (!locationVm.isLocationReady()) {
                Toast.makeText(getContext(),
                        "📍 Location not available.\nGo back to Home and get your GPS location first.",
                        Toast.LENGTH_LONG).show();
                return;
            }

            // Start with duplicate check
            startDuplicateCheck(imageUri);
        });

        binding.btnRetry.setOnClickListener(__ -> {
            submitVm.resetState();
            submitVm.resetDuplicateState();
            binding.cardStatus.setVisibility(View.GONE);
            binding.btnSubmit.setEnabled(true);
            binding.btnSubmit.setText("Submit report");
        });
    }

    // ── Duplicate check flow ──────────────────────────────────────────────────

    private void startDuplicateCheck(Uri imageUri) {
        double lat = locationVm.getLatitude();
        double lng = locationVm.getLongitude();

        // Show loading state on button
        binding.btnSubmit.setEnabled(false);
                binding.btnSubmit.setText("Checking duplicates…");
        binding.progressSubmit.setVisibility(View.VISIBLE);

        submitVm.checkDuplicate(imageUri, lat, lng);
    }

    private void handleDuplicateState(NetworkResult<DuplicateCheckResponse> state) {
        if (state == null) return;

        switch (state.status) {
            case LOADING:
                // Already shown progress in startDuplicateCheck()
                break;

            case SUCCESS:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(true);
                binding.btnSubmit.setText("Submit report");

                DuplicateCheckResponse dup = state.data;
                if (dup != null && dup.possibleDuplicate) {
                    showDuplicateWarningDialog(dup);
                } else {
                    // No duplicate — submit directly
                    submitNow(false);
                }
                break;

            case ERROR:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(true);
                binding.btnSubmit.setText("Submit report");
                Toast.makeText(getContext(),
                        "Could not check duplicates. Submitting anyway.",
                        Toast.LENGTH_SHORT).show();
                submitNow(false);
                break;
        }
    }

    /**
     * Show the ⚠️ Possible Duplicate warning dialog.
     *
     * The dialog displays:
     *  - Existing complaint ID
     *  - Similarity %
     *  - Distance in metres
     *  - Existing report status
     *  - Existing image thumbnail (via Glide, if available)
     *
     * Buttons:
     *  - Cancel → dismiss, do nothing (user stays on screen with their image intact)
     *  - Submit Anyway → submit with userConfirmed = true
     */
    private void showDuplicateWarningDialog(DuplicateCheckResponse dup) {
        if (getContext() == null) return;

        // Build dialog view
        View dialogView = getLayoutInflater().inflate(
                android.R.layout.simple_list_item_2, null);

        // Build message string
        String existingId = dup.existingReportId != null
                ? dup.existingReportId.substring(0, 8) + "…"
                : "Unknown";
        String existingStatus = dup.existingReportStatus != null
                ? dup.existingReportStatus : "Unknown";

        String message =
                "A similar report already exists near this location.\n\n" +
                "Existing report:  " + existingId + "\n" +
                "Image match:      " + String.format("%.1f%%", dup.similarity) + "\n" +
                "Distance:         " + String.format("%.1f m", dup.distanceMeters) + "\n" +
                "Current status:   " + existingStatus + "\n\n" +
                "Submit a new complaint only if this is a different pothole.";

        AlertDialog dialog = new AlertDialog.Builder(requireContext())
                .setTitle("Possible duplicate")
                .setMessage(message)
                .setCancelable(false)
                .setNegativeButton("Go back", (d, w) -> submitVm.resetDuplicateState())
                .setPositiveButton("Submit anyway", (d, w) -> submitNow(true))
                .create();

        dialog.show();
        dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setTextColor(0xFF8B9BB4);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setTextColor(0xFF818CF8);
    }

    private void submitNow(boolean userConfirmedDuplicate) {
        Uri imageUri = detectionVm.getImageUri();
        if (imageUri == null) return;
        submitVm.submit(
                imageUri,
                detectionVm.detectionResult.getValue(),
                locationVm.getLatitude(),
                locationVm.getLongitude(),
                userConfirmedDuplicate
        );
    }

    // ── Render AI result ──────────────────────────────────────────────────────

    private void renderResult(DetectionResult result) {
        if (result == null) return;

        Uri uri = detectionVm.getImageUri();
        if (uri != null) {
            binding.bboxOverlay.setImageUri(uri, requireContext());
        }
        binding.bboxOverlay.setDetectionResult(result);

        int count = result.boxes.size();
        binding.tvPotholeCount.setText(String.valueOf(count));

        if (count > 0) {
            BoundingBox top = result.boxes.get(0);
            binding.tvConfidence.setText(String.format("%.0f%%", top.confidence * 100));

            float area = top.getAreaRatio();
            String severity = area < 0.05f ? "low" : area < 0.15f ? "medium" : "high";
            String priority = area < 0.05f ? "low" : area < 0.15f ? "medium" : "high";
            binding.tvSeverity.setText(severity);
            binding.tvPriority.setText(priority);
        } else {
            binding.tvConfidence.setText("—");
            binding.tvSeverity.setText("none");
            binding.tvPriority.setText("—");
        }
        binding.tvInferTime.setText(result.inferenceTimeMs + " ms");

        if (result.isPlaceholder) {
            binding.tvPlaceholderBanner.setVisibility(View.VISIBLE);
        }
    }

    // ── Submit state ──────────────────────────────────────────────────────────

    private void handleSubmitState(NetworkResult<ReportResponse> state) {
        if (state == null) return;
        switch (state.status) {
            case LOADING:
                binding.progressSubmit.setVisibility(View.VISIBLE);
                binding.btnSubmit.setEnabled(false);
                binding.btnSubmit.setText("Uploading…");
                binding.cardStatus.setVisibility(View.GONE);
                break;
            case SUCCESS:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(false);
                binding.btnSubmit.setText("Submitted");
                binding.btnDone.setVisibility(View.VISIBLE);
                showSuccess(state.data);
                break;
            case ERROR:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(true);
                binding.btnSubmit.setText("Submit report");
                showError(state.message, state.code);
                break;
        }
    }

    private void showSuccess(ReportResponse r) {
        binding.cardStatus.setVisibility(View.VISIBLE);
        binding.cardStatus.setCardBackgroundColor(0xFF1A3A2A);
        binding.tvStatusTitle.setText("Report submitted");
        binding.tvStatusDetail.setText(
                "Severity: " + orDash(r != null ? r.severity : null) +
                "\nPriority: " + orDash(r != null ? r.priority : null) +
                "\nID: " + (r != null && r.id != null ? r.id.substring(0, 8) + "…" : "—"));
        binding.btnRetry.setVisibility(View.GONE);
    }

    private void showError(String msg, int code) {
        binding.cardStatus.setVisibility(View.VISIBLE);
        binding.cardStatus.setCardBackgroundColor(0xFF3A1A1A);
        binding.tvStatusTitle.setText("✗ " + (code > 0 ? "Error " + code : "Network Error"));
        binding.tvStatusDetail.setText(msg != null ? msg : "Unknown error");
        binding.btnRetry.setVisibility(View.VISIBLE);
    }

    private void goHome() {
        if (!isAdded()) return;
        detectionVm.clearSession();
        Navigation.findNavController(requireView()).popBackStack(R.id.nav_home, false);
    }

    private String orDash(String s) { return s != null ? s : "—"; }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
