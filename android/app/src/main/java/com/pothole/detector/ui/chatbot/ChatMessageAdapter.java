package com.pothole.detector.ui.chatbot;

import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.TextView;
import androidx.annotation.NonNull;
import androidx.recyclerview.widget.RecyclerView;
import com.pothole.detector.R;
import com.pothole.detector.data.api.ChatMessage;
import io.noties.markwon.Markwon;
import java.util.ArrayList;
import java.util.List;

public class ChatMessageAdapter extends RecyclerView.Adapter<RecyclerView.ViewHolder> {

    private static final int TYPE_USER = 1;
    private static final int TYPE_ASSISTANT = 2;
    private static final int TYPE_ERROR = 3;

    public interface OnRetryClickListener {
        void onRetryClick(ChatMessage errorMessage);
    }

    private final List<ChatMessage> items = new ArrayList<>();
    private final OnRetryClickListener retryListener;
    private Markwon markwon;

    public ChatMessageAdapter(OnRetryClickListener retryListener) {
        this.retryListener = retryListener;
    }

    public void submitList(List<ChatMessage> newItems) {
        items.clear();
        if (newItems != null) {
            items.addAll(newItems);
        }
        notifyDataSetChanged();
    }

    @Override
    public int getItemViewType(int position) {
        ChatMessage m = items.get(position);
        if (ChatMessage.ROLE_USER.equals(m.role)) return TYPE_USER;
        if (ChatMessage.ROLE_ERROR.equals(m.role)) return TYPE_ERROR;
        return TYPE_ASSISTANT;
    }

    @NonNull
    @Override
    public RecyclerView.ViewHolder onCreateViewHolder(@NonNull ViewGroup parent, int viewType) {
        LayoutInflater inf = LayoutInflater.from(parent.getContext());
        if (viewType == TYPE_USER) {
            return new UserVH(inf.inflate(R.layout.item_chat_user, parent, false));
        }
        if (viewType == TYPE_ERROR) {
            return new ErrorVH(inf.inflate(R.layout.item_chat_error, parent, false));
        }
        if (markwon == null) {
            markwon = ChatMarkdownFormatter.createMarkwon(parent.getContext());
        }
        return new AssistantVH(inf.inflate(R.layout.item_chat_assistant, parent, false));
    }

    @Override
    public void onBindViewHolder(@NonNull RecyclerView.ViewHolder holder, int position) {
        ChatMessage item = items.get(position);
        if (holder instanceof UserVH) {
            ((UserVH) holder).tvMessage.setText(item.content);
        } else if (holder instanceof AssistantVH) {
            ChatMarkdownFormatter.bindMarkdown(markwon, ((AssistantVH) holder).tvMessage, item.content);
        } else if (holder instanceof ErrorVH) {
            ErrorVH vh = (ErrorVH) holder;
            vh.tvError.setText(item.content);
            vh.btnRetry.setVisibility(item.isRetryable() ? View.VISIBLE : View.GONE);
            vh.btnRetry.setOnClickListener(v -> {
                if (retryListener != null) retryListener.onRetryClick(item);
            });
        }
    }

    @Override
    public int getItemCount() {
        return items.size();
    }

    static class UserVH extends RecyclerView.ViewHolder {
        final TextView tvMessage;
        UserVH(@NonNull View v) {
            super(v);
            tvMessage = v.findViewById(R.id.tv_chat_user_text);
        }
    }

    static class AssistantVH extends RecyclerView.ViewHolder {
        final TextView tvMessage;
        AssistantVH(@NonNull View v) {
            super(v);
            tvMessage = v.findViewById(R.id.tv_chat_assistant_text);
        }
    }

    static class ErrorVH extends RecyclerView.ViewHolder {
        final TextView tvError;
        final Button btnRetry;
        ErrorVH(@NonNull View v) {
            super(v);
            tvError = v.findViewById(R.id.tv_chat_error_text);
            btnRetry = v.findViewById(R.id.btn_chat_retry);
        }
    }
}
