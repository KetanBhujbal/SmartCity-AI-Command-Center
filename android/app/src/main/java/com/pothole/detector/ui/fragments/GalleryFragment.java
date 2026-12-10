package com.pothole.detector.ui.fragments;

import android.content.ContentResolver;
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
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.util.UUID;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

@AndroidEntryPoint
public class GalleryFragment extends Fragment {
    private FragmentGalleryBinding binding;
    private DetectionViewModel vm;
    private ExecutorService copyExecutor;

    private final ActivityResultLauncher<String> pickImage =
            registerForActivityResult(new ActivityResultContracts.GetContent(), uri -> {
                if (uri == null || !isAdded()) return;
                persistAndNavigate(uri);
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
        copyExecutor = Executors.newSingleThreadExecutor();
        binding.btnBack.setOnClickListener(x ->
                Navigation.findNavController(v).popBackStack(R.id.nav_home, false));
        binding.btnPickImage.setOnClickListener(x -> pickImage.launch("image/*"));
    }

    private void persistAndNavigate(Uri sourceUri) {
        final ContentResolver resolver = requireContext().getContentResolver();
        final File filesDir = requireContext().getFilesDir();
        copyExecutor.execute(() -> {
            Uri persistentUri = copyToAppStorage(resolver, filesDir, sourceUri);
            if (!isAdded()) return;
            requireActivity().runOnUiThread(() -> {
                if (!isAdded() || getView() == null) return;
                if (persistentUri == null) {
                    Toast.makeText(getContext(),
                            "Could not read selected image", Toast.LENGTH_SHORT).show();
                    return;
                }
                vm.setCapturedUri(persistentUri);
                Navigation.findNavController(requireView())
                        .navigate(R.id.action_gallery_to_complaint_type);
            });
        });
    }

    /**
     * Copies a transient gallery content:// URI into app-private storage so
     * history details remain readable after Android process restarts.
     */
    @Nullable
    private static Uri copyToAppStorage(ContentResolver resolver, File filesDir, Uri sourceUri) {
        String ext = ".jpg";
        String mime = resolver.getType(sourceUri);
        if ("image/png".equalsIgnoreCase(mime)) ext = ".png";
        else if ("image/webp".equalsIgnoreCase(mime)) ext = ".webp";

        File dir = new File(filesDir, "complaint_images");
        if (!dir.exists() && !dir.mkdirs()) return null;

        File dest = new File(dir, "gallery_" + UUID.randomUUID() + ext);
        try (InputStream in = resolver.openInputStream(sourceUri);
             OutputStream out = new FileOutputStream(dest)) {
            if (in == null) return null;
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            return Uri.fromFile(dest);
        } catch (Exception e) {
            // Best-effort cleanup of partial file
            //noinspection ResultOfMethodCallIgnored
            dest.delete();
            return null;
        }
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        if (copyExecutor != null) copyExecutor.shutdown();
        binding = null;
    }
}
