package com.pothole.detector.ui;

import android.net.Uri;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import com.pothole.detector.data.api.DualAnalysisResponse;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.repository.PotholeRepository;
import java.util.ArrayList;
import java.util.List;
import javax.inject.Inject;
import dagger.hilt.android.lifecycle.HiltViewModel;

/**
 * ViewModel for the two-photo pothole reporting workflow.
 *
 * Workflow:
 *   1. User selects/captures top-view photo → setTopViewUri()
 *   2. User selects/captures side-view photo → setSideViewUri()
 *   3. GPS is obtained from LocationViewModel (passed in before starting this flow)
 *   4. analyzeDual() → shows DualAnalysisState to user for confirmation
 *   5. User confirms → submitDual() → navigates to success/error screen
 *
 * State machines:
 *   dualAnalysisState : IDLE → LOADING → SUCCESS | ERROR
 *   submitState       : IDLE → LOADING → SUCCESS | ERROR
 */
@HiltViewModel
public class TwoViewViewModel extends ViewModel {

    private final PotholeRepository repository;

    // ── Photo URIs ────────────────────────────────────────────────────────────

    private final MutableLiveData<Uri> _topViewUri  = new MutableLiveData<>();
    private final MutableLiveData<Uri> _sideViewUri = new MutableLiveData<>();
    private final MutableLiveData<List<Uri>> _extraUris = new MutableLiveData<>(new ArrayList<>());
    public final LiveData<Uri> topViewUri  = _topViewUri;
    public final LiveData<Uri> sideViewUri = _sideViewUri;
    public final LiveData<List<Uri>> extraUris = _extraUris;

    private String roadType = "";
    private String trafficImportance = "";
    private Double referenceLengthCm;
    private Double referenceLengthPx;
    private Double pixelsPerCm;
    private Double depthReferenceCm;
    private Double depthReferencePx;

    // ── GPS ───────────────────────────────────────────────────────────────────

    private double lat = 0.0;
    private double lng = 0.0;

    // ── Analysis state ────────────────────────────────────────────────────────

    public enum AnalysisStep { IDLE, LOADING, SUCCESS, ERROR }

    private final MutableLiveData<AnalysisStep> _analysisStep =
            new MutableLiveData<>(AnalysisStep.IDLE);
    public final LiveData<AnalysisStep> analysisStep = _analysisStep;

    private final MutableLiveData<DualAnalysisResponse> _analysisResult =
            new MutableLiveData<>();
    public final LiveData<DualAnalysisResponse> analysisResult = _analysisResult;

    private final MutableLiveData<String> _analysisError = new MutableLiveData<>();
    public final LiveData<String> analysisError = _analysisError;

    // ── Submit state ──────────────────────────────────────────────────────────

    public enum SubmitStep { IDLE, LOADING, SUCCESS, ERROR }

    private final MutableLiveData<SubmitStep> _submitStep =
            new MutableLiveData<>(SubmitStep.IDLE);
    public final LiveData<SubmitStep> submitStep = _submitStep;

    private final MutableLiveData<ReportResponse> _submitResult = new MutableLiveData<>();
    public final LiveData<ReportResponse> submitResult = _submitResult;

    private final MutableLiveData<String> _submitError = new MutableLiveData<>();
    public final LiveData<String> submitError = _submitError;

    private final MutableLiveData<Integer> _submitHttpCode = new MutableLiveData<>(0);
    public final LiveData<Integer> submitHttpCode = _submitHttpCode;

    // ── Constructor ───────────────────────────────────────────────────────────

    @Inject
    public TwoViewViewModel(PotholeRepository repository) {
        this.repository = repository;
    }

    // ── Setters ───────────────────────────────────────────────────────────────

    public void setTopViewUri(Uri uri)  { _topViewUri.setValue(uri);  }
    public void setSideViewUri(Uri uri) { _sideViewUri.setValue(uri); }

    /** Up to three extra angles. Top and side stay required. */
    public void addExtraUri(Uri uri) {
        List<Uri> current = new ArrayList<>();
        if (_extraUris.getValue() != null) current.addAll(_extraUris.getValue());
        if (current.size() >= 3 || uri == null) return;
        current.add(uri);
        _extraUris.setValue(current);
    }

    public void setMeasurementContext(
            String roadType,
            String trafficImportance,
            Double referenceLengthCm,
            Double referenceLengthPx,
            Double pixelsPerCm,
            Double depthReferenceCm,
            Double depthReferencePx) {
        this.roadType = roadType == null ? "" : roadType.trim();
        this.trafficImportance = trafficImportance == null ? "" : trafficImportance.trim();
        this.referenceLengthCm = referenceLengthCm;
        this.referenceLengthPx = referenceLengthPx;
        this.pixelsPerCm = pixelsPerCm;
        this.depthReferenceCm = depthReferenceCm;
        this.depthReferencePx = depthReferencePx;
    }
    public void setLocation(double latitude, double longitude) {
        this.lat = latitude;
        this.lng = longitude;
    }

    // ── Queries ───────────────────────────────────────────────────────────────

    public boolean hasBothPhotos() {
        return _topViewUri.getValue()  != null
            && _sideViewUri.getValue() != null;
    }

    public boolean hasValidLocation() {
        return !(Math.abs(lat) < 0.001 && Math.abs(lng) < 0.001);
    }

    // ── Step 1: Analyze (no complaint created) ────────────────────────────────

    /**
     * Run YOLO inference + assessment on both photos.
     *
     * If the user presses "Analyze" without valid GPS or both photos selected,
     * the LiveData errors will be set with an appropriate user-facing message.
     */
    public void analyzeDual() {
        Uri topUri  = _topViewUri.getValue();
        Uri sideUri = _sideViewUri.getValue();

        if (topUri == null) {
            _analysisError.setValue("Please select or capture a top-view photo first.");
            return;
        }
        if (sideUri == null) {
            _analysisError.setValue("Please select or capture a side-view photo first.");
            return;
        }
        if (!hasValidLocation()) {
            _analysisError.setValue(
                "GPS location is required. Please ensure Location is enabled and try again."
            );
            return;
        }

        _analysisStep.setValue(AnalysisStep.LOADING);

        repository.analyzeDual(
                topUri, sideUri, _extraUris.getValue(), lat, lng,
                roadType, trafficImportance,
                referenceLengthCm, referenceLengthPx, pixelsPerCm,
                depthReferenceCm, depthReferencePx,
                new PotholeRepository.DualAnalysisCallback() {
                    @Override
                    public void onSuccess(DualAnalysisResponse response) {
                        _analysisResult.postValue(response);
                        _analysisStep.postValue(AnalysisStep.SUCCESS);
                    }

                    @Override
                    public void onError(String message) {
                        _analysisError.postValue(message);
                        _analysisStep.postValue(AnalysisStep.ERROR);
                    }
                });
    }

    // ── Step 2: Submit (creates the complaint) ────────────────────────────────

    /**
     * Submit the dual-view complaint to the server.
     *
     * @param userConfirmedDuplicate True when the user clicked "Submit Anyway"
     *                               after seeing a duplicate warning.
     */
    public void submitDual(boolean userConfirmedDuplicate) {
        Uri topUri  = _topViewUri.getValue();
        Uri sideUri = _sideViewUri.getValue();

        if (topUri == null || sideUri == null) {
            _submitError.setValue("Both photos are required to submit a report.");
            return;
        }
        if (!hasValidLocation()) {
            _submitError.setValue("GPS location is required.");
            return;
        }

        _submitStep.setValue(SubmitStep.LOADING);

        repository.submitDualReport(
                topUri, sideUri, _extraUris.getValue(), lat, lng, userConfirmedDuplicate,
                roadType, trafficImportance,
                referenceLengthCm, referenceLengthPx, pixelsPerCm,
                depthReferenceCm, depthReferencePx,
                new PotholeRepository.SubmitCallback() {
                    @Override
                    public void onSuccess(ReportResponse report, String localId) {
                        _submitResult.postValue(report);
                        _submitStep.postValue(SubmitStep.SUCCESS);
                    }

                    @Override
                    public void onError(String message, int httpCode) {
                        _submitError.postValue(message);
                        _submitHttpCode.postValue(httpCode);
                        _submitStep.postValue(SubmitStep.ERROR);
                    }
                });
    }

    // ── Reset ─────────────────────────────────────────────────────────────────

    /** Clear all state to start a fresh two-photo session. */
    public void reset() {
        _topViewUri.setValue(null);
        _sideViewUri.setValue(null);
        _extraUris.setValue(new ArrayList<>());
        roadType = "";
        trafficImportance = "";
        referenceLengthCm = null;
        referenceLengthPx = null;
        pixelsPerCm = null;
        depthReferenceCm = null;
        depthReferencePx = null;
        _analysisStep.setValue(AnalysisStep.IDLE);
        _analysisResult.setValue(null);
        _analysisError.setValue(null);
        _submitStep.setValue(SubmitStep.IDLE);
        _submitResult.setValue(null);
        _submitError.setValue(null);
        _submitHttpCode.setValue(0);
        lat = 0.0;
        lng = 0.0;
    }
}
