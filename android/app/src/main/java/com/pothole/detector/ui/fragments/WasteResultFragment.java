package com.pothole.detector.ui.fragments;

import android.Manifest;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.appcompat.app.AlertDialog;
import androidx.core.app.ActivityCompat;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.bumptech.glide.Glide;
import com.pothole.detector.R;
import com.pothole.detector.data.api.DuplicateCheckResponse;
import com.pothole.detector.data.api.NetworkResult;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.api.WastePredictResponse;
import com.pothole.detector.databinding.FragmentWasteResultBinding;
import com.pothole.detector.ui.DetectionViewModel;
import com.pothole.detector.ui.LocationViewModel;
import com.pothole.detector.ui.SubmitViewModel;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.Locale;
import java.util.Map;

/**
 * Waste classification result screen.
 *
 * Calls POST /api/v1/waste/predict, presents predicted category + confidence,
 * enforces manual category selection on low_confidence (< 0.60), allows manual
 * correction otherwise, and submits the complaint via existing duplicate/report flows.
 */
@AndroidEntryPoint
public class WasteResultFragment extends Fragment {

    private static final float CONFIDENCE_THRESHOLD = 0.60f;
    private static final String[] CATEGORIES = {
            "Hazardous", "Non-Recyclable", "Organic", "Recyclable"
    };

    private FragmentWasteResultBinding binding;
    private DetectionViewModel detectionVm;
    private SubmitViewModel submitVm;
    private LocationViewModel locationVm;

    private WastePredictResponse currentPrediction;
    private String selectedCategory;
    private boolean lowConfidenceMode;
    private boolean userManuallyAdjusted;
    private boolean programmaticCheck;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentWasteResultBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        detectionVm = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        submitVm    = new ViewModelProvider(this).get(SubmitViewModel.class);
        locationVm  = new ViewModelProvider(requireActivity()).get(LocationViewModel.class);

        Uri imageUri = detectionVm.getImageUri();
        if (imageUri == null) {
            Toast.makeText(getContext(), "No image selected", Toast.LENGTH_SHORT).show();
            goHome();
            return;
        }

        Glide.with(this).load(imageUri).centerCrop().into(binding.ivWastePreview);

        submitVm.wastePredictState.observe(getViewLifecycleOwner(), this::handlePredictState);
        submitVm.duplicateState.observe(getViewLifecycleOwner(), this::handleDuplicateState);
        submitVm.submitState.observe(getViewLifecycleOwner(), this::handleSubmitState);

        locationVm.location.observe(getViewLifecycleOwner(), loc -> refreshLocationCard());
        locationVm.error.observe(getViewLifecycleOwner(), err -> {
            if (err != null && binding != null) {
                binding.tvLocationWarning.setText("📍 " + err);
            }
            refreshLocationCard();
        });

        binding.rgWasteCategory.setOnCheckedChangeListener((group, checkedId) -> {
            if (programmaticCheck) return;
            selectedCategory = categoryForRadioId(checkedId);
            updateManualOverrideIndicator();
            updateSubmitButtonEnabled();
        });

        binding.btnBack.setOnClickListener(__ ->
                Navigation.findNavController(v).popBackStack());
        binding.btnDone.setOnClickListener(__ -> goHome());

        binding.btnRetryPredict.setOnClickListener(__ -> submitVm.predictWaste(imageUri));

        binding.btnFetchGps.setOnClickListener(__ -> requestGpsIfPermitted());

        binding.btnSubmit.setOnClickListener(__ -> onSubmitClicked());

        binding.btnRetry.setOnClickListener(__ -> {
            submitVm.resetState();
            submitVm.resetDuplicateState();
            binding.cardStatus.setVisibility(View.GONE);
            binding.btnRetry.setVisibility(View.GONE);
            updateSubmitButtonEnabled();
            binding.btnSubmit.setText("Submit Waste Complaint");
        });

        refreshLocationCard();

        // Restore cached result on rotation/back-stack re-entry, else trigger API prediction
        WastePredictResponse cached = detectionVm.getWasteResultValue();
        if (cached != null) {
            renderPrediction(cached);
        } else {
            submitVm.predictWaste(imageUri);
        }
    }

    private void handlePredictState(NetworkResult<WastePredictResponse> state) {
        if (state == null || binding == null) return;
        switch (state.status) {
            case LOADING:
                binding.cardPredictLoading.setVisibility(View.VISIBLE);
                binding.cardPredictError.setVisibility(View.GONE);
                binding.cardPrediction.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(false);
                break;

            case SUCCESS:
                binding.cardPredictLoading.setVisibility(View.GONE);
                binding.cardPredictError.setVisibility(View.GONE);
                if (state.data != null) {
                    detectionVm.setWasteResult(state.data);
                    renderPrediction(state.data);
                } else {
                    showPredictError("Prediction response was empty. Please retry.");
                }
                break;

            case ERROR:
                binding.cardPredictLoading.setVisibility(View.GONE);
                binding.cardPrediction.setVisibility(View.GONE);
                showPredictError(state.message != null ? state.message : "Waste prediction failed.");
                break;
        }
    }

    private void showPredictError(String message) {
        binding.cardPredictError.setVisibility(View.VISIBLE);
        binding.tvPredictError.setText(message);
        binding.btnSubmit.setEnabled(false);
    }

    private void renderPrediction(@NonNull WastePredictResponse res) {
        currentPrediction = res;
        binding.cardPredictLoading.setVisibility(View.GONE);
        binding.cardPredictError.setVisibility(View.GONE);
        binding.cardPrediction.setVisibility(View.VISIBLE);

        String predicted = res.predictedClass != null ? res.predictedClass : "—";
        binding.tvPredictedClass.setText(predicted);
        binding.tvWasteConfidence.setText(String.format(Locale.US, "%.1f%%", res.confidence * 100f));
        binding.tvWasteInferTime.setText(String.format(Locale.US, "%.0f ms", res.inferenceTimeMs));
        binding.tvProbabilities.setText(formatProbabilities(res.probabilities));

        float threshold = res.confidenceThreshold > 0 ? res.confidenceThreshold : CONFIDENCE_THRESHOLD;
        lowConfidenceMode = res.lowConfidence || res.confidence < threshold;

        programmaticCheck = true;
        if (lowConfidenceMode) {
            binding.layoutLowConfidence.setVisibility(View.VISIBLE);
            binding.rgWasteCategory.clearCheck();
            selectedCategory = null;
            userManuallyAdjusted = true;
        } else {
            binding.layoutLowConfidence.setVisibility(View.GONE);
            selectedCategory = predicted;
            checkRadioForCategory(predicted);
            userManuallyAdjusted = false;
        }
        programmaticCheck = false;

        updateManualOverrideIndicator();
        updateSubmitButtonEnabled();
    }

    private String formatProbabilities(Map<String, Float> probs) {
        if (probs == null || probs.isEmpty()) return "";
        StringBuilder sb = new StringBuilder("Class scores: ");
        boolean first = true;
        for (String cat : CATEGORIES) {
            Float score = probs.get(cat);
            if (score == null) continue;
            if (!first) sb.append(" · ");
            sb.append(cat).append(" ")
              .append(String.format(Locale.US, "%.0f%%", score * 100f));
            first = false;
        }
        return sb.toString();
    }

    private void checkRadioForCategory(String category) {
        if (category == null) {
            binding.rgWasteCategory.clearCheck();
            return;
        }
        switch (category) {
            case "Hazardous":
                binding.rgWasteCategory.check(R.id.rb_hazardous);
                break;
            case "Non-Recyclable":
                binding.rgWasteCategory.check(R.id.rb_non_recyclable);
                break;
            case "Organic":
                binding.rgWasteCategory.check(R.id.rb_organic);
                break;
            case "Recyclable":
                binding.rgWasteCategory.check(R.id.rb_recyclable);
                break;
            default:
                binding.rgWasteCategory.clearCheck();
                break;
        }
    }

    private String categoryForRadioId(int id) {
        if (id == R.id.rb_hazardous) return "Hazardous";
        if (id == R.id.rb_non_recyclable) return "Non-Recyclable";
        if (id == R.id.rb_organic) return "Organic";
        if (id == R.id.rb_recyclable) return "Recyclable";
        return null;
    }

    private void updateManualOverrideIndicator() {
        if (currentPrediction == null || selectedCategory == null) {
            binding.tvManualStatus.setVisibility(View.GONE);
            return;
        }
        boolean differs = !selectedCategory.equals(currentPrediction.predictedClass);
        userManuallyAdjusted = lowConfidenceMode || differs;
        if (differs) {
            binding.tvManualStatus.setVisibility(View.VISIBLE);
            binding.tvManualStatus.setText("Manual selection: " + selectedCategory
                    + " (AI predicted " + currentPrediction.predictedClass + ")");
        } else if (lowConfidenceMode) {
            binding.tvManualStatus.setVisibility(View.VISIBLE);
            binding.tvManualStatus.setText("Manually confirmed: " + selectedCategory);
        } else {
            binding.tvManualStatus.setVisibility(View.GONE);
        }
    }

    private boolean hasValidLocation() {
        return locationVm.isLocationReady()
                || detectionVm.getLatitude() != 0.0
                || detectionVm.getLongitude() != 0.0;
    }

    private double effectiveLat() {
        return locationVm.isLocationReady()
                ? locationVm.getLatitude()
                : detectionVm.getLatitude();
    }

    private double effectiveLng() {
        return locationVm.isLocationReady()
                ? locationVm.getLongitude()
                : detectionVm.getLongitude();
    }

    private void refreshLocationCard() {
        if (binding == null) return;
        binding.cardLocationWarning.setVisibility(hasValidLocation() ? View.GONE : View.VISIBLE);
    }

    private void requestGpsIfPermitted() {
        boolean fineOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_FINE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        boolean coarseOk = ActivityCompat.checkSelfPermission(
                requireContext(), Manifest.permission.ACCESS_COARSE_LOCATION)
                == PackageManager.PERMISSION_GRANTED;
        if (!fineOk && !coarseOk) {
            Toast.makeText(getContext(),
                    "Grant location permission on Home screen to attach GPS coordinates.",
                    Toast.LENGTH_LONG).show();
            return;
        }
        binding.tvLocationWarning.setText("📍 Fetching GPS coordinates…");
        locationVm.requestLocation();
    }

    private void updateSubmitButtonEnabled() {
        boolean alreadySubmitted = submitVm.submitState.getValue() != null
                && submitVm.submitState.getValue().status == NetworkResult.Status.SUCCESS;
        boolean canSubmit = !alreadySubmitted
                && currentPrediction != null
                && selectedCategory != null;
        binding.btnSubmit.setEnabled(canSubmit);
    }

    private void onSubmitClicked() {
        Uri imageUri = detectionVm.getImageUri();
        if (imageUri == null) {
            Toast.makeText(getContext(), "No image to submit", Toast.LENGTH_SHORT).show();
            return;
        }
        if (currentPrediction == null || selectedCategory == null) {
            Toast.makeText(getContext(),
                    "Please select one of the four waste categories first.",
                    Toast.LENGTH_SHORT).show();
            return;
        }
        if (!hasValidLocation()) {
            refreshLocationCard();
            Toast.makeText(getContext(),
                    "📍 Location not available. Tap 'Get GPS Location' or return to Home.",
                    Toast.LENGTH_LONG).show();
            return;
        }

        binding.btnSubmit.setEnabled(false);
        binding.btnSubmit.setText("Checking duplicates…");
        binding.progressSubmit.setVisibility(View.VISIBLE);
        submitVm.checkDuplicate(imageUri, effectiveLat(), effectiveLng(), "WASTE");
    }

    private void handleDuplicateState(NetworkResult<DuplicateCheckResponse> state) {
        if (state == null || binding == null) return;
        switch (state.status) {
            case LOADING:
                break;
            case SUCCESS:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setText("Submit Waste Complaint");
                updateSubmitButtonEnabled();
                DuplicateCheckResponse dup = state.data;
                if (dup != null && dup.possibleDuplicate) {
                    showDuplicateWarningDialog(dup);
                } else {
                    submitNow(false);
                }
                break;
            case ERROR:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setText("Submit Waste Complaint");
                updateSubmitButtonEnabled();
                Toast.makeText(getContext(),
                        "Could not check duplicates. Submitting anyway.",
                        Toast.LENGTH_SHORT).show();
                submitNow(false);
                break;
        }
    }

    private void showDuplicateWarningDialog(DuplicateCheckResponse dup) {
        if (getContext() == null) return;
        String existingId = dup.existingReportId != null
                ? dup.existingReportId.substring(0, Math.min(8, dup.existingReportId.length())) + "…"
                : "Unknown";
        String existingStatus = dup.existingReportStatus != null ? dup.existingReportStatus : "Unknown";

        String message =
                "A similar waste report already exists near this location.\n\n" +
                "Existing report:  " + existingId + "\n" +
                "Image match:      " + String.format(Locale.US, "%.1f%%", dup.similarity) + "\n" +
                "Distance:         " + String.format(Locale.US, "%.1f m", dup.distanceMeters) + "\n" +
                "Current status:   " + existingStatus + "\n\n" +
                "Submit a new complaint only if this is a different waste issue.";

        new AlertDialog.Builder(requireContext())
                .setTitle("Possible duplicate")
                .setMessage(message)
                .setCancelable(false)
                .setNegativeButton("Go back", (d, w) -> submitVm.resetDuplicateState())
                .setPositiveButton("Submit anyway", (d, w) -> submitNow(true))
                .show();
    }

    private void submitNow(boolean userConfirmedDuplicate) {
        Uri imageUri = detectionVm.getImageUri();
        if (imageUri == null || currentPrediction == null || selectedCategory == null) return;
        submitVm.submitWaste(
                imageUri,
                selectedCategory,
                currentPrediction.confidence,
                currentPrediction.probabilities,
                userManuallyAdjusted,
                currentPrediction.modelVersion,
                currentPrediction.inferenceTimeMs,
                effectiveLat(),
                effectiveLng(),
                userConfirmedDuplicate
        );
    }

    private void handleSubmitState(NetworkResult<ReportResponse> state) {
        if (state == null || binding == null) return;
        switch (state.status) {
            case LOADING:
                binding.progressSubmit.setVisibility(View.VISIBLE);
                binding.btnSubmit.setEnabled(false);
                binding.btnSubmit.setText("Submitting…");
                binding.cardStatus.setVisibility(View.GONE);
                binding.btnRetry.setVisibility(View.GONE);
                break;
            case SUCCESS:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(false);
                binding.btnSubmit.setText("Submitted");
                binding.btnDone.setVisibility(View.VISIBLE);
                binding.btnRetry.setVisibility(View.GONE);
                showSubmitSuccess(state.data);
                break;
            case ERROR:
                binding.progressSubmit.setVisibility(View.GONE);
                binding.btnSubmit.setEnabled(true);
                binding.btnSubmit.setText("Submit Waste Complaint");
                showSubmitError(state.message, state.code);
                break;
        }
    }

    private void showSubmitSuccess(ReportResponse r) {
        binding.cardStatus.setVisibility(View.VISIBLE);
        binding.cardStatus.setCardBackgroundColor(0xFFDCFCE7);
        binding.tvStatusTitle.setText("Waste Complaint Submitted");
        String cat = r != null && r.wasteCategory != null ? r.wasteCategory : selectedCategory;
        String idShort = (r != null && r.id != null)
                ? r.id.substring(0, Math.min(8, r.id.length())) + "…" : "—";
        binding.tvStatusDetail.setText(
                "Type: WASTE\nCategory: " + cat
                + (userManuallyAdjusted ? " (Manually verified)" : "")
                + "\nPriority: " + (r != null && r.priority != null ? r.priority : "—")
                + "\nID: " + idShort);
    }

    private void showSubmitError(String msg, int code) {
        binding.cardStatus.setVisibility(View.VISIBLE);
        binding.cardStatus.setCardBackgroundColor(0xFFFEF2F2);
        binding.tvStatusTitle.setText("✗ " + (code > 0 ? "Error " + code : "Network Error"));
        binding.tvStatusDetail.setText(msg != null ? msg : "Submission failed");
        binding.btnRetry.setVisibility(View.VISIBLE);
    }

    private void goHome() {
        if (!isAdded()) return;
        detectionVm.clearSession();
        Navigation.findNavController(requireView()).popBackStack(R.id.nav_home, false);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}
