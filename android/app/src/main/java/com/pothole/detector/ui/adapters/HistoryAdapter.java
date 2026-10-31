package com.pothole.detector.ui.adapters;

import android.view.*;
import androidx.annotation.NonNull;
import androidx.recyclerview.widget.DiffUtil;
import androidx.recyclerview.widget.ListAdapter;
import androidx.recyclerview.widget.RecyclerView;
import com.bumptech.glide.Glide;
import com.pothole.detector.data.local.DetectionEntity;
import com.pothole.detector.databinding.ItemHistoryBinding;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

public class HistoryAdapter extends ListAdapter<DetectionEntity, HistoryAdapter.VH> {
    public interface OnItemClick { void onItemClick(DetectionEntity item); }
    private final OnItemClick listener;
    private static final SimpleDateFormat SDF =
            new SimpleDateFormat("dd MMM yyyy  HH:mm", Locale.US);

    public HistoryAdapter(OnItemClick listener) {
        super(DIFF);
        this.listener = listener;
    }

    @NonNull @Override
    public VH onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        return new VH(ItemHistoryBinding.inflate(
                LayoutInflater.from(parent.getContext()), parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull VH vh, int pos) {
        DetectionEntity e = getItem(pos);
        vh.b.tvSeverity.setText(e.severity);
        vh.b.tvConfidence.setText(String.format(Locale.US, "%.0f%%", e.confidence * 100));
        vh.b.tvDate.setText(SDF.format(new Date(e.timestamp)));
        vh.b.tvLocation.setText(String.format(Locale.US, "%.4f, %.4f", e.latitude, e.longitude));
        vh.b.tvPriority.setText(e.priority);

        Glide.with(vh.itemView)
                .load(e.imageUri)
                .centerCrop()
                .into(vh.b.imgThumb);

        int color;
        switch (e.severity) {
            case "HIGH":   color = 0xFFEF4444; break;
            case "MEDIUM": color = 0xFFF59E0B; break;
            default:       color = 0xFF22C55E; break;
        }
        vh.b.tvSeverity.setTextColor(color);
        vh.itemView.setOnClickListener(x -> listener.onItemClick(e));
    }

    static class VH extends RecyclerView.ViewHolder {
        final ItemHistoryBinding b;
        VH(@NonNull ItemHistoryBinding b) { super(b.getRoot()); this.b = b; }
    }

    private static final DiffUtil.ItemCallback<DetectionEntity> DIFF =
            new DiffUtil.ItemCallback<>() {
                @Override public boolean areItemsTheSame(@NonNull DetectionEntity a, @NonNull DetectionEntity b) {
                    return a.id.equals(b.id);
                }
                @Override public boolean areContentsTheSame(@NonNull DetectionEntity a, @NonNull DetectionEntity b) {
                    return a.submittedToServer == b.submittedToServer
                            && a.confidence == b.confidence;
                }
            };
}
