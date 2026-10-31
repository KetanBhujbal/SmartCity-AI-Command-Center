package com.pothole.detector.ui.fragments;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.view.*;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.cardview.widget.CardView;
import androidx.core.content.FileProvider;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.ui.LocationViewModel;
import com.pothole.detector.ui.TwoViewViewModel;
import dagger.hilt.android.AndroidEntryPoint;
import java.io.File;
import java.io.IOException;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/**
 * Fragment for the two-photo upload selection screen.
 *
 * Responsibilities:
 *   - Allow user to select/capture top-view and side-view photos
 *   - Show GPS status from LocationViewModel
 *   - Enable "Analyze" button once both photos and GPS are ready
 *   - Trigger analyzeDual() and navigate to TwoViewResultFragment on success
 *
 * Navigation:
 *   nav_two_view → (on success) nav_two_view_result
 */
@AndroidEntryPoint
public class TwoViewFragment extends Fragment {

    private TwoViewViewModel viewModel;
    private LocationViewModel locationVm;

    private ImageView imgTopPreview, imgSidePreview;
    private TextView tvTopStatus, tvSideStatus, tvGpsStatus, tvError;
    private Button btnTopCamera, btnTopGallery, btnSideCamera, btnSideGallery;
    private Button btnAnalyze, btnBack;
    private ProgressBar progressAnalyze;
    private CardView cardError;

    // Tracks which photo slot is being captured: "top" or "side"
    private String activeSlot = null;
    // Temp file URI for camera capture
    private Uri cameraOutputUri = null;

    // ── Activity result launchers ─────────────────────────────────────────────

    private final ActivityResultLauncher<Intent> cameraLauncher =
            registerForActivityResult(new ActivityResultContracts.StartActivityForResult(),
                    result -> {
                        if (result.getResultCode() == Activity.RESULT_OK && cameraOutputUri != null) {
                            applyPhoto(activeSlot, cameraOutputUri);
                        }
                    });

    private final ActivityResultLauncher<Intent> galleryLauncher =
            registerForActivityResult(new ActivityResultContracts.StartActivityForResult(),
                    result -> {
                        if (result.getResultCode() == Activity.RESULT_OK
                                && result.getData() != null
                                && result.getData().getData() != null) {
                            applyPhoto(activeSlot, result.getData().getData());
                        }
                    });

    // ── Fragment lifecycle ────────────────────────────────────────────────────

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        return inf.inflate(R.layout.fragment_two_view, c, false);
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);

        viewModel  = new ViewModelProvider(requireActivity()).get(TwoViewViewModel.class);
        locationVm = new ViewModelProvider(requireActivity()).get(LocationViewModel.class);

        // Bind views
        imgTopPreview   = view.findViewById(R.id.img_top_preview);
        imgSidePreview  = view.findViewById(R.id.img_side_preview);
        tvTopStatus     = view.findViewById(R.id.tv_top_status);
        tvSideStatus    = view.findViewById(R.id.tv_side_status);
        tvGpsStatus     = view.findViewById(R.id.tv_gps_status);
        tvError         = view.findViewById(R.id.tv_error);
        btnTopCamera    = view.findViewById(R.id.btn_top_camera);
        btnTopGallery   = view.findViewById(R.id.btn_top_gallery);
        btnSideCamera   = view.findViewById(R.id.btn_side_camera);
        btnSideGallery  = view.findViewById(R.id.btn_side_gallery);
        btnAnalyze      = view.findViewById(R.id.btn_analyze);
        btnBack         = view.findViewById(R.id.btn_two_view_back);
        progressAnalyze = view.findViewById(R.id.progress_analyze);
        cardError       = view.findViewById(R.id.card_error);

        // Wire buttons
        btnBack.setOnClickListener(v -> requireActivity().onBackPressed());
        btnTopCamera.setOnClickListener(v -> launchCamera("top"));
        btnTopGallery.setOnClickListener(v -> launchGallery("top"));
        btnSideCamera.setOnClickListener(v -> launchCamera("side"));
        btnSideGallery.setOnClickListener(v -> launchGallery("side"));
        Button btnAddExtra = view.findViewById(R.id.btn_add_extra);
        TextView tvExtraCount = view.findViewById(R.id.tv_extra_count);
        LinearLayout extraRow = view.findViewById(R.id.extra_preview_row);
        EditText etRoad = view.findViewById(R.id.et_road_type);
        EditText etTraffic = view.findViewById(R.id.et_traffic);
        EditText etRefCm = view.findViewById(R.id.et_ref_cm);
        EditText etRefPx = view.findViewById(R.id.et_ref_px);
        EditText etPixels = view.findViewById(R.id.et_pixels_per_cm);
        EditText etDepthCm = view.findViewById(R.id.et_depth_cm);
        EditText etDepthPx = view.findViewById(R.id.et_depth_px);
        btnAddExtra.setOnClickListener(v -> launchGallery("extra"));
        viewModel.extraUris.observe(getViewLifecycleOwner(), uris -> {
            int count = uris == null ? 0 : uris.size();
            tvExtraCount.setText("Extra angles: " + count + " of 3");
            btnAddExtra.setEnabled(count < 3);
            extraRow.removeAllViews();
            if (uris == null) return;
            for (Uri uri : uris) {
                ImageView thumb = new ImageView(requireContext());
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(72, 72);
                lp.setMarginEnd(8);
                thumb.setLayoutParams(lp);
                thumb.setScaleType(ImageView.ScaleType.CENTER_CROP);
                thumb.setImageURI(uri);
                extraRow.addView(thumb);
            }
        });
        btnAnalyze.setOnClickListener(v -> {
            cardError.setVisibility(View.GONE);
            viewModel.setMeasurementContext(
                    etRoad.getText().toString(),
                    etTraffic.getText().toString(),
                    parseOptional(etRefCm),
                    parseOptional(etRefPx),
                    parseOptional(etPixels),
                    parseOptional(etDepthCm),
                    parseOptional(etDepthPx)
            );
            viewModel.analyzeDual();
        });

        // Observe GPS (LocationViewModel exposes a single Location LiveData)
        locationVm.location.observe(getViewLifecycleOwner(), loc -> {
            double lat = locationVm.getLatitude();
            double lng = locationVm.getLongitude();
            if (loc != null && (Math.abs(lat) > 0.001 || Math.abs(lng) > 0.001)) {
                viewModel.setLocation(lat, lng);
                tvGpsStatus.setText("✅ GPS ready: " + String.format("%.5f, %.5f", lat, lng));
                tvGpsStatus.setBackgroundColor(0xFF003300);
                tvGpsStatus.setTextColor(0xFF4CAF50);
            } else {
                tvGpsStatus.setText("⚠ Waiting for GPS…");
                tvGpsStatus.setBackgroundColor(0xFF332000);
                tvGpsStatus.setTextColor(0xFFF59E0B);
            }
            refreshAnalyzeButton();
        });

        // Observe photo URIs
        viewModel.topViewUri.observe(getViewLifecycleOwner(), uri -> {
            if (uri != null) {
                imgTopPreview.setImageURI(uri);
                imgTopPreview.setColorFilter(null);
                tvTopStatus.setText("✅ Top-view photo selected");
                tvTopStatus.setTextColor(0xFF4CAF50);
            }
            refreshAnalyzeButton();
        });

        viewModel.sideViewUri.observe(getViewLifecycleOwner(), uri -> {
            if (uri != null) {
                imgSidePreview.setImageURI(uri);
                imgSidePreview.setColorFilter(null);
                tvSideStatus.setText("✅ Side-view photo selected");
                tvSideStatus.setTextColor(0xFF4CAF50);
            }
            refreshAnalyzeButton();
        });

        // Observe analysis state
        viewModel.analysisStep.observe(getViewLifecycleOwner(), step -> {
            switch (step) {
                case IDLE:
                    progressAnalyze.setVisibility(View.GONE);
                    btnAnalyze.setEnabled(viewModel.hasBothPhotos() && viewModel.hasValidLocation());
                    break;
                case LOADING:
                    progressAnalyze.setVisibility(View.VISIBLE);
                    btnAnalyze.setEnabled(false);
                    cardError.setVisibility(View.GONE);
                    break;
                case SUCCESS:
                    progressAnalyze.setVisibility(View.GONE);
                    // Navigate to result screen
                    Navigation.findNavController(view)
                              .navigate(R.id.action_two_view_to_result);
                    break;
                case ERROR:
                    progressAnalyze.setVisibility(View.GONE);
                    btnAnalyze.setEnabled(true);
                    break;
            }
        });

        viewModel.analysisError.observe(getViewLifecycleOwner(), err -> {
            if (err != null && !err.isEmpty()) {
                tvError.setText("⚠ " + err);
                cardError.setVisibility(View.VISIBLE);
            }
        });
    }

    // ── Helpers ───────────────────────────────────────────────────────────────

    private void refreshAnalyzeButton() {
        btnAnalyze.setEnabled(
            viewModel.hasBothPhotos()
            && viewModel.hasValidLocation()
            && viewModel.analysisStep.getValue() != TwoViewViewModel.AnalysisStep.LOADING
        );
    }

    private void applyPhoto(String slot, Uri uri) {
        if ("top".equals(slot)) {
            viewModel.setTopViewUri(uri);
        } else if ("side".equals(slot)) {
            viewModel.setSideViewUri(uri);
        } else if ("extra".equals(slot)) {
            viewModel.addExtraUri(uri);
        }
    }

    private Double parseOptional(EditText field) {
        String text = field.getText() == null ? "" : field.getText().toString().trim();
        if (text.isEmpty()) return null;
        try {
            double value = Double.parseDouble(text);
            return value > 0 ? value : null;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private void launchCamera(String slot) {
        activeSlot = slot;
        try {
            File photoFile = createTempImageFile();
            cameraOutputUri = FileProvider.getUriForFile(
                requireContext(),
                requireContext().getPackageName() + ".provider",
                photoFile
            );
            Intent intent = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            intent.putExtra(MediaStore.EXTRA_OUTPUT, cameraOutputUri);
            cameraLauncher.launch(intent);
        } catch (IOException e) {
            tvError.setText("⚠ Could not create camera output file: " + e.getMessage());
            cardError.setVisibility(View.VISIBLE);
        }
    }

    private void launchGallery(String slot) {
        activeSlot = slot;
        Intent intent = new Intent(Intent.ACTION_PICK,
                MediaStore.Images.Media.EXTERNAL_CONTENT_URI);
        intent.setType("image/*");
        galleryLauncher.launch(intent);
    }

    private File createTempImageFile() throws IOException {
        String timestamp = new SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(new Date());
        File storageDir = requireActivity().getCacheDir();
        return File.createTempFile("POTHOLE_" + timestamp + "_", ".jpg", storageDir);
    }
}
