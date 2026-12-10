package com.pothole.detector.ui.worker;

import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.fragment.app.Fragment;
import androidx.navigation.Navigation;
import androidx.recyclerview.widget.LinearLayoutManager;
import androidx.recyclerview.widget.RecyclerView;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.AssignmentResponse;
import com.pothole.detector.data.local.AuthPrefs;
import com.pothole.detector.databinding.FragmentWorkerJobsBinding;
import com.pothole.detector.databinding.ItemWorkerJobBinding;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.ArrayList;
import java.util.List;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

/**
 * Shows the list of all assignments for the logged-in worker.
 * Supports filtering by status (All, Assigned, In Progress, Completed).
 */
@AndroidEntryPoint
public class WorkerJobsFragment extends Fragment {

    @Inject ApiService apiService;
    private FragmentWorkerJobsBinding binding;
    private AuthPrefs prefs;

    private List<AssignmentResponse> allJobs = new ArrayList<>();
    private String activeFilter = "all";
    private JobsAdapter adapter;

    @Override
    public View onCreateView(@NonNull LayoutInflater inf, ViewGroup c, Bundle s) {
        binding = FragmentWorkerJobsBinding.inflate(inf, c, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View v, @Nullable Bundle s) {
        super.onViewCreated(v, s);
        prefs = new AuthPrefs(requireContext());

        adapter = new JobsAdapter();
        binding.recyclerJobs.setLayoutManager(new LinearLayoutManager(requireContext()));
        binding.recyclerJobs.setAdapter(adapter);

        // Filter buttons
        binding.btnFilterAll.setOnClickListener(x -> applyFilter("all"));
        binding.btnFilterAssigned.setOnClickListener(x -> applyFilter("assigned"));
        binding.btnFilterInProgress.setOnClickListener(x -> applyFilter("in_progress"));
        binding.btnFilterCompleted.setOnClickListener(x -> applyFilter("completed_by_worker"));

        loadJobs();
    }

    private void loadJobs() {
        binding.progressBar.setVisibility(View.VISIBLE);
        binding.emptyState.setVisibility(View.GONE);

        apiService.getMyAssignments("Bearer " + prefs.getToken())
                .enqueue(new Callback<List<AssignmentResponse>>() {
            @Override
            public void onResponse(@NonNull Call<List<AssignmentResponse>> call,
                                   @NonNull Response<List<AssignmentResponse>> response) {
                if (!isAdded() || binding == null) return;
                binding.progressBar.setVisibility(View.GONE);
                if (response.isSuccessful() && response.body() != null) {
                    allJobs = response.body();
                    applyFilter(activeFilter);
                } else {
                    Toast.makeText(requireContext(), "Failed to load assignments", Toast.LENGTH_SHORT).show();
                }
            }

            @Override
            public void onFailure(@NonNull Call<List<AssignmentResponse>> call, @NonNull Throwable t) {
                if (!isAdded() || binding == null) return;
                binding.progressBar.setVisibility(View.GONE);
                Toast.makeText(requireContext(), "Network error: " + t.getMessage(), Toast.LENGTH_SHORT).show();
            }
        });
    }

    private void applyFilter(String filter) {
        activeFilter = filter;
        List<AssignmentResponse> filtered = new ArrayList<>();
        for (AssignmentResponse a : allJobs) {
            if ("all".equals(filter) || filter.equals(a.status)) {
                filtered.add(a);
            }
        }
        adapter.setJobs(filtered);

        if (filtered.isEmpty()) {
            binding.emptyState.setVisibility(View.VISIBLE);
            binding.recyclerJobs.setVisibility(View.GONE);
        } else {
            binding.emptyState.setVisibility(View.GONE);
            binding.recyclerJobs.setVisibility(View.VISIBLE);
        }
    }

    // ── Adapter ───────────────────────────────────────────────────────────────

    class JobsAdapter extends RecyclerView.Adapter<JobsAdapter.VH> {

        private List<AssignmentResponse> jobs = new ArrayList<>();

        void setJobs(List<AssignmentResponse> list) {
            jobs = list;
            notifyDataSetChanged();
        }

        @NonNull
        @Override
        public VH onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
            ItemWorkerJobBinding b = ItemWorkerJobBinding.inflate(
                    LayoutInflater.from(parent.getContext()), parent, false);
            return new VH(b);
        }

        @Override
        public void onBindViewHolder(@NonNull VH holder, int position) {
            AssignmentResponse a = jobs.get(position);
            holder.bind(a);
        }

        @Override
        public int getItemCount() { return jobs.size(); }

        class VH extends RecyclerView.ViewHolder {
            final ItemWorkerJobBinding b;
            VH(ItemWorkerJobBinding b) { super(b.getRoot()); this.b = b; }

            void bind(AssignmentResponse a) {
                // Short ID
                String shortId = a.complaintId != null && a.complaintId.length() > 8
                        ? "#" + a.complaintId.substring(0, 8) + "…"
                        : "#" + a.complaintId;
                b.tvItemId.setText(shortId);

                // Address
                String address = (a.report != null && a.report.address != null && !a.report.address.isEmpty())
                        ? a.report.address : "📍 " + (a.report != null
                        ? String.format("%.4f, %.4f", a.report.latitude, a.report.longitude)
                        : "—");
                b.tvItemAddress.setText(address);

                // Complaint type & Severity / Waste category badge
                boolean isWaste = a.report != null && "WASTE".equalsIgnoreCase(a.report.complaintType);
                if (isWaste) {
                    b.tvItemType.setVisibility(View.VISIBLE);
                    b.tvItemType.setText("WASTE");
                    String cat = a.report.wasteCategory != null && !a.report.wasteCategory.isEmpty()
                            ? a.report.wasteCategory : "Waste";
                    Double conf = a.report.wasteConfidence != null
                            ? a.report.wasteConfidence : a.report.confidence;
                    String confTxt = (conf != null && conf > 0)
                            ? String.format(java.util.Locale.US, " · %.0f%%", conf * 100.0)
                            : "";
                    b.tvItemSeverity.setText(cat.toUpperCase(java.util.Locale.US) + confTxt);
                } else {
                    b.tvItemType.setVisibility(View.GONE);
                    String severity = a.report != null && a.report.severity != null ? a.report.severity : "—";
                    b.tvItemSeverity.setText(severity.toUpperCase(java.util.Locale.US));
                }

                // Date
                String date = a.assignedAt != null
                        ? "Assigned: " + a.assignedAt.substring(0, Math.min(10, a.assignedAt.length()))
                        : "—";
                b.tvItemDate.setText(date);

                // Status
                b.tvItemStatus.setText(a.status != null ? a.status.replace("_", " ") : "—");

                // Action button label
                String btnLabel;
                switch (a.status != null ? a.status : "") {
                    case "assigned":           btnLabel = "▶ Start Work";   break;
                    case "in_progress":        btnLabel = "✔ Complete";     break;
                    case "completed_by_worker": btnLabel = "🔍 View Details"; break;
                    default:                   btnLabel = "View Details";   break;
                }
                b.btnItemAction.setText(btnLabel);

                // Navigate to detail
                b.btnItemAction.setOnClickListener(v -> {
                    Bundle args = new Bundle();
                    args.putString("assignmentId", a.assignmentId);
                    Navigation.findNavController(itemView)
                            .navigate(R.id.action_jobs_to_detail, args);
                });
            }
        }
    }

    @Override
    public void onDestroyView() { super.onDestroyView(); binding = null; }
}
