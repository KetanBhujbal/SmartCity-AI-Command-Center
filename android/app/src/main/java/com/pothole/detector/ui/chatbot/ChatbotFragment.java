package com.pothole.detector.ui.chatbot;

import android.content.Context;
import android.os.Bundle;
import android.util.TypedValue;
import android.view.LayoutInflater;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.content.ContextCompat;
import androidx.fragment.app.Fragment;
import androidx.lifecycle.ViewModelProvider;
import androidx.navigation.Navigation;
import androidx.recyclerview.widget.LinearLayoutManager;
import com.google.android.material.card.MaterialCardView;
import com.pothole.detector.R;
import com.pothole.detector.databinding.FragmentChatbotBinding;
import dagger.hilt.android.AndroidEntryPoint;
import java.util.List;

/**
 * Shared SmartCity AI Assistant screen used by both Citizen and Worker roles.
 */
@AndroidEntryPoint
public class ChatbotFragment extends Fragment {

    private FragmentChatbotBinding binding;
    private ChatbotViewModel viewModel;
    private ChatMessageAdapter adapter;

    @Nullable
    @Override
    public View onCreateView(
            @NonNull LayoutInflater inflater,
            @Nullable ViewGroup container,
            @Nullable Bundle savedInstanceState
    ) {
        binding = FragmentChatbotBinding.inflate(inflater, container, false);
        return binding.getRoot();
    }

    @Override
    public void onViewCreated(@NonNull View view, @Nullable Bundle savedInstanceState) {
        super.onViewCreated(view, savedInstanceState);

        viewModel = new ViewModelProvider(this).get(ChatbotViewModel.class);
        viewModel.syncSessionWithActiveAccount();

        binding.tvChatRoleBadge.setText(
                viewModel.isWorkerRole()
                        ? getString(R.string.chatbot_worker_badge)
                        : getString(R.string.chatbot_citizen_badge)
        );

        LinearLayoutManager layoutManager = new LinearLayoutManager(requireContext());
        layoutManager.setStackFromEnd(true);
        binding.rvChatMessages.setLayoutManager(layoutManager);

        adapter = new ChatMessageAdapter(errorItem -> viewModel.retryMessage(errorItem));
        binding.rvChatMessages.setAdapter(adapter);

        binding.btnChatBack.setOnClickListener(v -> {
            hideKeyboard();
            if (!Navigation.findNavController(v).navigateUp()) {
                requireActivity().getOnBackPressedDispatcher().onBackPressed();
            }
        });

        binding.btnChatClear.setOnClickListener(v -> viewModel.clearConversation());
        binding.btnSendChat.setOnClickListener(v -> submitInputText());

        binding.etChatInput.setOnEditorActionListener((tv, actionId, event) -> {
            if (actionId == EditorInfo.IME_ACTION_SEND) {
                submitInputText();
                return true;
            }
            return false;
        });

        binding.etChatInput.setOnFocusChangeListener((v, hasFocus) -> {
            if (hasFocus) scrollToBottom();
        });

        populateSuggestedChips(viewModel.getSuggestedQuestions());

        viewModel.getMessages().observe(getViewLifecycleOwner(), list -> {
            adapter.submitList(list);
            scrollToBottom();
        });

        viewModel.getIsLoading().observe(getViewLifecycleOwner(), loading -> {
            boolean busy = Boolean.TRUE.equals(loading);
            binding.layoutTypingIndicator.setVisibility(busy ? View.VISIBLE : View.GONE);
            binding.btnSendChat.setEnabled(!busy);
            binding.btnChatClear.setEnabled(!busy);
            if (busy) scrollToBottom();
        });

        viewModel.getValidationEvent().observe(getViewLifecycleOwner(), msg -> {
            if (msg != null && !msg.isEmpty()) {
                Toast.makeText(requireContext(), msg, Toast.LENGTH_SHORT).show();
                viewModel.clearValidationEvent();
            }
        });
    }

    private void submitInputText() {
        String raw = binding.etChatInput.getText() != null
                ? binding.etChatInput.getText().toString()
                : "";
        String trimmed = raw.trim();
        if (trimmed.isEmpty()) {
            Toast.makeText(requireContext(), R.string.chatbot_empty_error, Toast.LENGTH_SHORT).show();
            return;
        }
        if (trimmed.length() > ChatbotViewModel.MAX_MESSAGE_LENGTH) {
            Toast.makeText(
                    requireContext(),
                    "Message exceeds " + ChatbotViewModel.MAX_MESSAGE_LENGTH + " characters.",
                    Toast.LENGTH_SHORT
            ).show();
            return;
        }
        binding.etChatInput.setText("");
        viewModel.sendMessage(trimmed);
    }

    private void populateSuggestedChips(List<String> prompts) {
        binding.layoutSuggestedPrompts.removeAllViews();
        int padH = dp(12);
        int padV = dp(7);
        int marginEnd = dp(8);

        for (String prompt : prompts) {
            MaterialCardView chip = new MaterialCardView(requireContext());
            chip.setCardBackgroundColor(ContextCompat.getColor(requireContext(), R.color.chip_bg));
            chip.setStrokeColor(ContextCompat.getColor(requireContext(), R.color.chip_stroke));
            chip.setStrokeWidth(dp(1));
            chip.setRadius(dp(16));
            chip.setCardElevation(0f);
            chip.setClickable(true);
            chip.setFocusable(true);

            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(
                    ViewGroup.LayoutParams.WRAP_CONTENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT
            );
            lp.setMarginEnd(marginEnd);
            chip.setLayoutParams(lp);

            TextView tv = new TextView(requireContext());
            tv.setText(prompt);
            tv.setTextColor(ContextCompat.getColor(requireContext(), R.color.accent_text));
            tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12);
            tv.setPadding(padH, padV, padH, padV);
            chip.addView(tv);

            chip.setOnClickListener(v -> {
                if (Boolean.TRUE.equals(viewModel.getIsLoading().getValue())) return;
                hideKeyboard();
                viewModel.sendMessage(prompt);
            });

            binding.layoutSuggestedPrompts.addView(chip);
        }
    }

    private void scrollToBottom() {
        if (binding == null || adapter == null) return;
        int count = adapter.getItemCount();
        if (count > 0) {
            binding.rvChatMessages.post(() -> {
                if (binding != null && adapter.getItemCount() > 0) {
                    binding.rvChatMessages.smoothScrollToPosition(adapter.getItemCount() - 1);
                }
            });
        }
    }

    private void hideKeyboard() {
        if (!isAdded()) return;
        InputMethodManager imm = (InputMethodManager) requireContext()
                .getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null && binding != null) {
            imm.hideSoftInputFromWindow(binding.etChatInput.getWindowToken(), 0);
        }
    }

    private int dp(int value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    @Override
    public void onDestroyView() {
        super.onDestroyView();
        binding = null;
    }
}
