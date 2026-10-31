package com.pothole.detector.ui.fragments;

import android.os.Bundle;
import android.view.*;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.recyclerview.widget.LinearLayoutManager;
import com.pothole.detector.data.local.DetectionDao;
import com.pothole.detector.data.local.DetectionEntity;
import com.pothole.detector.databinding.FragmentHistoryBinding;
import com.pothole.detector.ui.adapters.HistoryAdapter;
import dagger.hilt.android.AndroidEntryPoint;
import javax.inject.Inject;

@AndroidEntryPoint
public class HistoryFragment extends Fragment {
    @Inject DetectionDao dao;
    private FragmentHistoryBinding binding;
    private HistoryAdapter adapter;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentHistoryBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);

        adapter = new HistoryAdapter(item -> {
            // Navigate to details — pass id via BackStack
            Bundle args = new Bundle();
            args.putString("detectionId", item.id);
            androidx.navigation.Navigation.findNavController(v)
                    .navigate(com.pothole.detector.R.id.action_history_to_details, args);
        });

        binding.recyclerHistory.setLayoutManager(new LinearLayoutManager(getContext()));
        binding.recyclerHistory.setAdapter(adapter);

        dao.getAllLive().observe(getViewLifecycleOwner(), items -> {
            adapter.submitList(items);
            binding.tvEmpty.setVisibility(items.isEmpty() ? View.VISIBLE : View.GONE);
        });
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
