package com.pothole.detector.ui.fragments;

import android.annotation.SuppressLint;
import android.os.Bundle;
import android.view.*;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.MapMarkerResponse;
import com.pothole.detector.databinding.FragmentMapBinding;
import dagger.hilt.android.AndroidEntryPoint;
import org.json.JSONArray;
import org.json.JSONObject;
import javax.inject.Inject;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Map of submitted pothole reports.
 *
 * Drawn with OpenStreetMap inside a WebView, so the app does not need a
 * Google Maps key or an extra map library. Markers come from
 * GET /api/v1/reports/map. Tapping a pin opens that report.
 */
@AndroidEntryPoint
public class MapFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentMapBinding binding;
    private boolean pageReady;
    private String pendingMarkers;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentMapBinding.inflate(inf, c, false);
        WebView web = binding.map;
        web.getSettings().setJavaScriptEnabled(true);
        web.getSettings().setDomStorageEnabled(true);
        web.setBackgroundColor(0xFF0F172A);
        web.addJavascriptInterface(new MarkerBridge(), "Android");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                pageReady = true;
                if (pendingMarkers != null) pushMarkers(pendingMarkers);
            }
        });
        web.loadUrl("file:///android_asset/map.html");
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        loadMarkers();
    }

    @Override
    public void onResume() {
        super.onResume();
        if (binding != null) binding.map.onResume();
    }

    @Override
    public void onPause() {
        if (binding != null) binding.map.onPause();
        super.onPause();
    }

    private void loadMarkers() {
        binding.mapProgress.setVisibility(View.VISIBLE);

        apiService.getMapMarkers(null, null).enqueue(new Callback<List<MapMarkerResponse>>() {
            @Override
            public void onResponse(@NonNull Call<List<MapMarkerResponse>> c,
                                   @NonNull Response<List<MapMarkerResponse>> r) {
                if (!isAdded() || binding == null) return;
                binding.mapProgress.setVisibility(View.GONE);

                if (!r.isSuccessful() || r.body() == null) {
                    Toast.makeText(requireContext(), "Failed to load map data", Toast.LENGTH_SHORT).show();
                    return;
                }

                List<MapMarkerResponse> withGps = new ArrayList<>();
                int noGps = 0;
                for (MapMarkerResponse rep : r.body()) {
                    if (rep.latitude == 0.0 && rep.longitude == 0.0) noGps++;
                    else withGps.add(rep);
                }
                showMarkers(withGps);

                if (noGps > 0 && withGps.isEmpty()) {
                    binding.bannerNoGps.setVisibility(View.VISIBLE);
                } else if (noGps > 0) {
                    Toast.makeText(requireContext(),
                            noGps + " report(s) have no GPS location",
                            Toast.LENGTH_SHORT).show();
                }
                binding.cardAdmin.setVisibility(withGps.isEmpty() ? View.VISIBLE : View.GONE);
            }

            @Override
            public void onFailure(@NonNull Call<List<MapMarkerResponse>> c, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.mapProgress.setVisibility(View.GONE);
                Toast.makeText(requireContext(),
                        "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void showMarkers(List<MapMarkerResponse> reports) {
        try {
            JSONArray arr = new JSONArray();
            for (MapMarkerResponse rep : reports) {
                String when = "";
                if (rep.detectedAt != null && rep.detectedAt.length() >= 10) {
                    when = rep.detectedAt.substring(0, 10);
                }
                boolean isWaste = "WASTE".equalsIgnoreCase(rep.complaintType);
                String label = rep.severity == null ? "LOW" : rep.severity.toUpperCase(Locale.US);
                String displayLabel = isWaste
                        ? "Waste: " + (rep.wasteCategory != null ? rep.wasteCategory : "Unknown")
                        : label + " severity";
                float displayConf = (isWaste && rep.wasteConfidence != null)
                        ? rep.wasteConfidence : rep.confidence;
                JSONObject o = new JSONObject();
                o.put("id", rep.id);
                o.put("lat", rep.latitude);
                o.put("lng", rep.longitude);
                o.put("severity", rep.severity == null ? "low" : rep.severity.toLowerCase(Locale.US));
                o.put("label", displayLabel);
                o.put("snippet", String.format(Locale.US, "Confidence: %.0f%%%s",
                        displayConf * 100, when.isEmpty() ? "" : " · " + when));
                arr.put(o);
            }
            pendingMarkers = arr.toString();
            if (pageReady) pushMarkers(pendingMarkers);
        } catch (Exception e) {
            Toast.makeText(requireContext(), "Could not draw map markers", Toast.LENGTH_SHORT).show();
        }
    }

    private void pushMarkers(String json) {
        if (binding == null) return;
        String quoted = JSONObject.quote(json);
        binding.map.evaluateJavascript("setMarkers(" + quoted + ")", null);
    }

    private void openReport(String reportId) {
        if (getView() == null) return;
        var navController = Navigation.findNavController(requireView());
        if (navController.getCurrentDestination() != null
                && navController.getCurrentDestination().getId() == R.id.nav_map) {
            Bundle args = new Bundle();
            args.putString("detectionId", reportId);
            navController.navigate(R.id.action_map_to_details, args);
        }
    }

    private class MarkerBridge {
        @JavascriptInterface
        public void onMarker(String reportId) {
            if (getActivity() == null) return;
            getActivity().runOnUiThread(() -> {
                if (isAdded()) openReport(reportId);
            });
        }
    }

    @Override
    public void onDestroyView() {
        if (binding != null) {
            binding.map.destroy();
        }
        binding = null;
        super.onDestroyView();
    }
}
