package com.pothole.detector.ui;

import android.net.Uri;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import com.pothole.detector.data.api.DuplicateCheckResponse;
import com.pothole.detector.data.api.NetworkResult;
import com.pothole.detector.data.api.ReportResponse;
import com.pothole.detector.data.detector.DetectionResult;
import com.pothole.detector.data.repository.PotholeRepository;
import dagger.hilt.android.lifecycle.HiltViewModel;
import javax.inject.Inject;

/**
 * ViewModel for the Submit Report flow.
 *
 * Flow:
 *   1. ResultFragment calls checkDuplicate() → duplicateState LiveData
 *   2. If possible duplicate → show warning dialog
 *   3. User taps "Submit Anyway" or "No duplicate found" → submitReport()
 *   4. submitState LiveData drives the UI
 *
 * GPS (lat/lng) is taken from LocationViewModel (activity-scoped).
 */
@HiltViewModel
public class SubmitViewModel extends ViewModel {

    private final PotholeRepository repo;

    // Submit state
    private final MutableLiveData<NetworkResult<ReportResponse>> _state =
            new MutableLiveData<>();
    public final LiveData<NetworkResult<ReportResponse>> submitState = _state;

    // Duplicate check state
    private final MutableLiveData<NetworkResult<DuplicateCheckResponse>> _dupState =
            new MutableLiveData<>();
    public final LiveData<NetworkResult<DuplicateCheckResponse>> duplicateState = _dupState;

    private String lastLocalId;

    @Inject
    public SubmitViewModel(PotholeRepository repo) {
        this.repo = repo;
    }

    // ── Duplicate check ───────────────────────────────────────────────────────

    /**
     * Run the duplicate check. Emits LOADING → SUCCESS(result) | ERROR(msg)
     * on duplicateState.
     *
     * @param imageUri URI of the selected image
     * @param lat      Pre-captured GPS latitude
     * @param lng      Pre-captured GPS longitude
     */
    public void checkDuplicate(Uri imageUri, double lat, double lng) {
        // Always start a fresh check — a stale LOADING must not block future
        // duplicate checks (e.g. after navigation interruption / process death).
        _dupState.setValue(NetworkResult.loading());

        repo.checkDuplicate(imageUri, lat, lng, new PotholeRepository.DuplicateCallback() {
            @Override
            public void onResult(DuplicateCheckResponse result) {
                _dupState.postValue(NetworkResult.success(result));
            }
            @Override
            public void onError(String message) {
                _dupState.postValue(NetworkResult.error(
                        message != null ? message : "Duplicate check failed", 0));
            }
        });
    }

    // ── Submit ────────────────────────────────────────────────────────────────

    /**
     * Submit the pothole report.
     *
     * @param imageUri              Image URI
     * @param detectionResult       AI result
     * @param lat                   GPS latitude (pre-captured)
     * @param lng                   GPS longitude (pre-captured)
     * @param userConfirmedDuplicate True when user tapped "Submit Anyway"
     */
    public void submit(Uri imageUri, DetectionResult detectionResult,
                       double lat, double lng, boolean userConfirmedDuplicate) {
        if (_state.getValue() != null &&
                _state.getValue().status == NetworkResult.Status.LOADING) {
            return; // prevent double submit
        }
        _state.setValue(NetworkResult.loading());

        repo.submitReport(imageUri, detectionResult, lat, lng,
                userConfirmedDuplicate,
                new PotholeRepository.SubmitCallback() {
                    @Override
                    public void onSuccess(ReportResponse report, String localId) {
                        lastLocalId = localId;
                        _state.postValue(NetworkResult.success(report));
                    }
                    @Override
                    public void onError(String message, int httpCode) {
                        _state.postValue(NetworkResult.error(message, httpCode));
                    }
                });
    }

    /** Reset submit state so the button can be tapped again after an error. */
    public void resetState() {
        _state.setValue(null);
    }

    /** Reset duplicate state (e.g., when returning from warning dialog). */
    public void resetDuplicateState() {
        _dupState.setValue(null);
    }

    public String getLastLocalId() { return lastLocalId; }
}
