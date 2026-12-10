package com.pothole.detector.ui;

import android.graphics.Bitmap;
import android.net.Uri;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import com.pothole.detector.data.api.WastePredictResponse;
import com.pothole.detector.data.detector.DetectionResult;
import com.pothole.detector.data.detector.TFLiteDetector;
import dagger.hilt.android.lifecycle.HiltViewModel;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.inject.Inject;

@HiltViewModel
public class DetectionViewModel extends ViewModel {

    private final TFLiteDetector detector;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();

    private final MutableLiveData<DetectionResult> _result = new MutableLiveData<>();
    private final MutableLiveData<Boolean> _loading = new MutableLiveData<>(false);
    private final MutableLiveData<Uri> _capturedUri = new MutableLiveData<>();
    private final MutableLiveData<String> _complaintType = new MutableLiveData<>("POTHOLE");
    private final MutableLiveData<WastePredictResponse> _wasteResult = new MutableLiveData<>();

    public final LiveData<DetectionResult> result = _result;
    public final LiveData<DetectionResult> detectionResult = _result;  // alias
    public final LiveData<Boolean> loading = _loading;
    public final LiveData<Uri> capturedUri = _capturedUri;
    public final LiveData<String> complaintType = _complaintType;
    public final LiveData<WastePredictResponse> wasteResult = _wasteResult;

    // Location captured just before image analysis
    private double capturedLat = 0.0;
    private double capturedLng = 0.0;

    @Inject
    public DetectionViewModel(TFLiteDetector detector) {
        this.detector = detector;
    }

    /** Safe to call from any thread — CameraX calls onImageSaved on a bg thread. */
    public void setCapturedUri(Uri uri) {
        _result.setValue(null);
        _wasteResult.setValue(null);
        _complaintType.setValue("POTHOLE");
        _capturedUri.setValue(uri);
    }

    public void setComplaintType(String type) {
        _complaintType.setValue(type);
    }

    public String getComplaintType() {
        String val = _complaintType.getValue();
        return val != null ? val : "POTHOLE";
    }

    public void setWasteResult(WastePredictResponse response) {
        _wasteResult.setValue(response);
    }

    public WastePredictResponse getWasteResultValue() {
        return _wasteResult.getValue();
    }

    public void clearSession() {
        _result.setValue(null);
        _wasteResult.setValue(null);
        _complaintType.setValue("POTHOLE");
        _capturedUri.setValue(null);
        capturedLat = 0.0;
        capturedLng = 0.0;
    }

    /** Store the GPS fix captured just before the image was taken. */
    public void setLocation(double lat, double lng) {
        capturedLat = lat;
        capturedLng = lng;
    }

    public double getLatitude()  { return capturedLat; }
    public double getLongitude() { return capturedLng; }

    /** Returns the URI currently held in LiveData (nullable). */
    public Uri getImageUri() {
        return _capturedUri.getValue();
    }

    public void runDetection(Bitmap bitmap) {
        _loading.setValue(true);
        executor.submit(() -> {
            DetectionResult r = detector.detect(bitmap);
            _result.postValue(r);
            _loading.postValue(false);
        });
    }

    @Override
    protected void onCleared() {
        executor.shutdown();
    }
}
