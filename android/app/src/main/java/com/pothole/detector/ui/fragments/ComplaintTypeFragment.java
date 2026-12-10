package com.pothole.detector.ui.fragments;

import android.net.Uri;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.bumptech.glide.Glide;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentComplaintTypeBinding;
import com.pothole.detector.ui.DetectionViewModel;
import dagger.hilt.android.AndroidEntryPoint;

/**
 * Intermediate step after photo capture/gallery selection allowing the user
 * to choose between Pothole detection (YOLOv8) and Waste classification.
 */
@AndroidEntryPoint
public class ComplaintTypeFragment extends Fragment {

    private FragmentComplaintTypeBinding binding;
    private DetectionViewModel detectionVm;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentComplaintTypeBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        detectionVm = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);

        Uri uri = detectionVm.getImageUri();
        if (uri == null) {
            Toast.makeText(getContext(), "No image selected", Toast.LENGTH_SHORT).show();
            Navigation.findNavController(v).popBackStack(R.id.nav_home, false);
            return;
        }

        Glide.with(this).load(uri).centerCrop().into(binding.ivPreview);

        binding.btnBack.setOnClickListener(x ->
                Navigation.findNavController(v).popBackStack());

        binding.cardTypePothole.setOnClickListener(x -> {
            detectionVm.setComplaintType("POTHOLE");
            Navigation.findNavController(v)
                    .navigate(R.id.action_complaint_type_to_detect);
        });

        binding.cardTypeWaste.setOnClickListener(x -> {
            detectionVm.setComplaintType("WASTE");
            Navigation.findNavController(v)
                    .navigate(R.id.action_complaint_type_to_waste_result);
        });
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}
