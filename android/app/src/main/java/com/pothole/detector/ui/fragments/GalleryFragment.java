package com.pothole.detector.ui.fragments;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.widget.Toast;
import androidx.activity.result.ActivityResultLauncher;
import androidx.activity.result.contract.ActivityResultContracts;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentGalleryBinding;
import com.pothole.detector.ui.DetectionViewModel;
import dagger.hilt.android.AndroidEntryPoint;

@AndroidEntryPoint
public class GalleryFragment extends Fragment {
    private FragmentGalleryBinding binding;
    private DetectionViewModel vm;

    private final ActivityResultLauncher<String> pickImage =
            registerForActivityResult(new ActivityResultContracts.GetContent(), uri -> {
                if (uri != null && isAdded() && getView() != null) {
                    vm.setCapturedUri(uri);
                    Navigation.findNavController(requireView())
                            .navigate(R.id.action_gallery_to_detect);
                }
            });

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentGalleryBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        vm = new ViewModelProvider(requireActivity()).get(DetectionViewModel.class);
        binding.btnBack.setOnClickListener(x ->
                Navigation.findNavController(v).popBackStack(R.id.nav_home, false));
        binding.btnPickImage.setOnClickListener(x -> pickImage.launch("image/*"));
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
