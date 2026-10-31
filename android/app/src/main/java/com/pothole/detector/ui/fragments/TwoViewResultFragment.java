package com.pothole.detector.ui.fragments;

import android.os.Bundle;
import android.view.*;
import android.net.Uri;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.ProgressBar;
import android.widget.TextView;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.cardview.widget.CardView;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.data.api.DualAnalysisResponse;
import com.pothole.detector.ui.TwoViewViewModel;
import dagger.hilt.android.AndroidEntryPoint;

/**
 * Fragment that displays the dual-view assessment result and allows the user
 * to confirm and submit the complaint.
 *
 * This fragment receives results from TwoViewViewModel.analysisResult and
 * shows them in a structured, transparent UI with appropriate disclaimers.
 *
 * After successful submission, the ViewModel is reset and the user can
 * navigate back to home.
 */
@AndroidEntryPoint
public class TwoViewResultFragment extends Fragment {

    private TwoViewViewModel viewModel;

    // Combined assessment views
    private TextView tvCombinedSeverity, tvPriorityScore, tvPriorityCategory;
    private TextView tvAssessmentQuality, tvExplanation;
    private TextView tvReviewWarning, tvDisagreeWarning, tvPhotoRequests;

    // Top view views
    private TextView tvTopDetected, tvTopConfidence, tvTopArea, tvTopPlaceholderWarning;

    // Side view views
    private TextView tvSideDetected, tvDepthCue, tvSideConfidence;
    private TextView tvDeformationNotes, tvSidePlaceholderWarning;

    // Submit controls
    private Button btnSubmitDual, btnResultBack, btnDoneDual;
    private ProgressBar progressSubmitDual;
    private CardView cardSubmitStatus;
    private TextView tvSubmitStatusTitle, tvSubmitStatusDetail;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        return inf.inflate(R.layout.fragment_two_view_result, c, false);
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);

        viewModel = new ViewModelProvider(requireActivity()).get(TwoViewViewModel.class);

        // Bind combined assessment views
        tvCombinedSeverity    = view.findViewById(R.id.tv_combined_severity);
        tvPriorityScore       = view.findViewById(R.id.tv_priority_score);
        tvPriorityCategory    = view.findViewById(R.id.tv_priority_category);
        tvAssessmentQuality   = view.findViewById(R.id.tv_assessment_quality);
        tvExplanation         = view.findViewById(R.id.tv_explanation);
        tvReviewWarning       = view.findViewById(R.id.tv_review_warning);
        tvDisagreeWarning     = view.findViewById(R.id.tv_disagree_warning);
        tvPhotoRequests       = view.findViewById(R.id.tv_photo_requests);

        // Bind top view views
        tvTopDetected              = view.findViewById(R.id.tv_top_detected);
        tvTopConfidence            = view.findViewById(R.id.tv_top_confidence);
        tvTopArea                  = view.findViewById(R.id.tv_top_area);
        tvTopPlaceholderWarning    = view.findViewById(R.id.tv_top_placeholder_warning);

        // Bind side view views
        tvSideDetected             = view.findViewById(R.id.tv_side_detected);
        tvDepthCue                 = view.findViewById(R.id.tv_depth_cue);
        tvSideConfidence           = view.findViewById(R.id.tv_side_confidence);
        tvDeformationNotes         = view.findViewById(R.id.tv_deformation_notes);
        tvSidePlaceholderWarning   = view.findViewById(R.id.tv_side_placeholder_warning);

        // Bind submit controls
        btnSubmitDual      = view.findViewById(R.id.btn_submit_dual);
        btnResultBack      = view.findViewById(R.id.btn_result_back);
        btnDoneDual        = view.findViewById(R.id.btn_done_dual);
        progressSubmitDual = view.findViewById(R.id.progress_submit_dual);
        cardSubmitStatus   = view.findViewById(R.id.card_submit_status);
        tvSubmitStatusTitle  = view.findViewById(R.id.tv_submit_status_title);
        tvSubmitStatusDetail = view.findViewById(R.id.tv_submit_status_detail);
        ImageView imgResultTop  = view.findViewById(R.id.img_result_top);
        ImageView imgResultSide = view.findViewById(R.id.img_result_side);

        // Wire buttons
        btnResultBack.setOnClickListener(v -> requireActivity().onBackPressed());
        btnSubmitDual.setOnClickListener(v -> viewModel.submitDual(false));
        btnDoneDual.setOnClickListener(v -> {
            viewModel.reset();
            Navigation.findNavController(view).navigate(R.id.nav_home);
        });

        viewModel.topViewUri.observe(getViewLifecycleOwner(), uri -> showPhoto(imgResultTop, uri));
        viewModel.sideViewUri.observe(getViewLifecycleOwner(), uri -> showPhoto(imgResultSide, uri));

        // Observe analysis result (populate UI)
        viewModel.analysisResult.observe(getViewLifecycleOwner(), result -> {
            if (result != null) populateAssessment(result);
        });

        // Observe submit state
        viewModel.submitStep.observe(getViewLifecycleOwner(), step -> {
            switch (step) {
                case IDLE:
                    progressSubmitDual.setVisibility(View.GONE);
                    btnSubmitDual.setEnabled(true);
                    break;
                case LOADING:
                    progressSubmitDual.setVisibility(View.VISIBLE);
                    btnSubmitDual.setEnabled(false);
                    cardSubmitStatus.setVisibility(View.GONE);
                    break;
                case SUCCESS:
                    progressSubmitDual.setVisibility(View.GONE);
                    showSubmitSuccess();
                    break;
                case ERROR:
                    progressSubmitDual.setVisibility(View.GONE);
                    btnSubmitDual.setEnabled(true);
                    break;
            }
        });

        viewModel.submitError.observe(getViewLifecycleOwner(), err -> {
            if (err != null && !err.isEmpty()) {
                showSubmitError(err);
            }
        });

        viewModel.submitResult.observe(getViewLifecycleOwner(), report -> {
            if (report != null) {
                tvSubmitStatusTitle.setText("✅ Report Submitted");
                String severity = report.combinedSeverity != null
                        ? report.combinedSeverity : report.severity;
                String priority = report.priorityCategory != null
                        ? report.priorityCategory : report.priority;
                String score = report.priorityScore != null
                        ? String.format("\nPriority score: %.0f/100", report.priorityScore)
                        : "";
                tvSubmitStatusDetail.setText(
                    "Report ID: " + report.id
                    + "\nSeverity: " + severity
                    + "\nPriority: " + priority
                    + score
                );
            }
        });
    }

    // ── Populate assessment UI ────────────────────────────────────────────────

    private void populateAssessment(DualAnalysisResponse r) {
        DualAnalysisResponse.CombinedAssessment ca = r.combinedAssessment;
        DualAnalysisResponse.TopView tv = r.topView;
        DualAnalysisResponse.SideView sv = r.sideView;

        if (ca == null) return;

        // Combined assessment
        tvCombinedSeverity.setText(ca.severity != null ? ca.severity : "—");
        tvCombinedSeverity.setTextColor(severityColor(ca.severity));
        tvPriorityScore.setText(String.format("%.0f", ca.priorityScore));
        tvPriorityCategory.setText(ca.priorityCategory != null ? ca.priorityCategory : "—");
        tvAssessmentQuality.setText(ca.assessmentQuality != null ? ca.assessmentQuality : "—");
        tvExplanation.setText(ca.explanation != null ? ca.explanation : "");
        if (r.photoRequests != null && !r.photoRequests.isEmpty()) {
            StringBuilder requests = new StringBuilder("Another photo can improve this:\n");
            for (DualAnalysisResponse.PhotoRequest request : r.photoRequests) {
                String viewName = request.view != null ? request.view : "extra";
                requests.append("• ").append(viewName).append(" view — ")
                        .append(request.reason != null ? request.reason : "").append("\n");
            }
            requests.append("You can still submit. Unknown measurements stay unknown.");
            tvPhotoRequests.setText(requests.toString().trim());
            tvPhotoRequests.setVisibility(View.VISIBLE);
            btnSubmitDual.setText("Submit with unknown measurements");
        } else {
            tvPhotoRequests.setVisibility(View.GONE);
            btnSubmitDual.setText("Submit Report");
        }

        // Review / disagree warnings
        tvReviewWarning.setVisibility(ca.manualReviewRequired ? View.VISIBLE : View.GONE);
        tvDisagreeWarning.setVisibility(ca.viewsDisagree ? View.VISIBLE : View.GONE);

        // Top view
        if (tv != null) {
            tvTopDetected.setText(tv.detected ? "Yes" : "No");
            tvTopDetected.setTextColor(tv.detected ? 0xFF4CAF50 : 0xFFFF5252);
            tvTopConfidence.setText(String.format("%.0f%%", tv.confidence * 100));
            tvTopArea.setText(tv.areaClass != null ? tv.areaClass : "—");
            tvTopPlaceholderWarning.setVisibility(tv.isPlaceholder ? View.VISIBLE : View.GONE);
        }

        // Side view
        if (sv != null) {
            tvSideDetected.setText(sv.detected ? "Yes" : "No");
            tvSideDetected.setTextColor(sv.detected ? 0xFF4CAF50 : 0xFFFF5252);
            tvDepthCue.setText(formatDepthCue(sv.depthCue));
            tvSideConfidence.setText(String.format("%.0f%%", sv.confidence * 100));
            tvDeformationNotes.setText(sv.deformationNotes != null ? sv.deformationNotes : "");
            tvSidePlaceholderWarning.setVisibility(sv.isPlaceholder ? View.VISIBLE : View.GONE);
        }
    }

    private void showPhoto(ImageView view, Uri uri) {
        if (uri == null) return;
        view.setImageURI(null);
        view.setImageURI(uri);
    }

    private String formatDepthCue(String depthCue) {
        if (depthCue == null || "unavailable".equalsIgnoreCase(depthCue)) {
            return "Unknown / Requires Additional Measurement";
        }
        switch (depthCue.toLowerCase()) {
            case "low":        return "Low (visual est.)";
            case "moderate":   return "Moderate (visual est.)";
            case "high":       return "High (visual est.)";
            default:           return "Unavailable";
        }
    }

    private int severityColor(String severity) {
        if (severity == null) return 0xFFCCCCCC;
        switch (severity.toUpperCase()) {
            case "HIGH":   return 0xFFFF5252;
            case "MEDIUM": return 0xFFF59E0B;
            case "LOW":    return 0xFF4CAF50;
            default:       return 0xFFCCCCCC;
        }
    }

    // ── Submit state helpers ──────────────────────────────────────────────────

    private void showSubmitSuccess() {
        cardSubmitStatus.setCardBackgroundColor(0xFF1B3A1B);
        cardSubmitStatus.setVisibility(View.VISIBLE);
        btnSubmitDual.setVisibility(View.GONE);
        btnDoneDual.setVisibility(View.VISIBLE);
    }

    private void showSubmitError(String message) {
        tvSubmitStatusTitle.setText("⚠ Submission Failed");
        tvSubmitStatusDetail.setText(message);
        cardSubmitStatus.setCardBackgroundColor(0xFF2A0000);
        cardSubmitStatus.setVisibility(View.VISIBLE);
    }
}
