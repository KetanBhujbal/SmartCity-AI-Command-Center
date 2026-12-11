package com.pothole.detector.ui.chatbot;

import android.content.Context;
import androidx.annotation.NonNull;
import androidx.lifecycle.LiveData;
import androidx.lifecycle.MutableLiveData;
import androidx.lifecycle.ViewModel;
import com.google.gson.Gson;
import com.pothole.detector.data.api.ApiService;
import com.pothole.detector.data.api.ChatMessage;
import com.pothole.detector.data.api.ChatRequest;
import com.pothole.detector.data.api.ChatResponse;
import com.pothole.detector.data.local.AuthPrefs;
import dagger.hilt.android.lifecycle.HiltViewModel;
import dagger.hilt.android.qualifiers.ApplicationContext;
import java.io.IOException;
import java.net.ConnectException;
import java.net.SocketTimeoutException;
import java.net.UnknownHostException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import javax.inject.Inject;
import retrofit2.Call;
import retrofit2.Callback;
import retrofit2.Response;

@HiltViewModel
public class ChatbotViewModel extends ViewModel {

    public static final int MAX_MESSAGE_LENGTH = 1000;
    private static final int MAX_HISTORY_TURNS = 10;

    private static final List<String> CITIZEN_SUGGESTIONS = Arrays.asList(
            "What is my complaint status?",
            "Show my pending complaints.",
            "How do I report a pothole?",
            "Explain waste categories."
    );

    private static final List<String> WORKER_SUGGESTIONS = Arrays.asList(
            "Show my assigned tasks.",
            "Which task should I complete first?",
            "How do I complete a complaint?",
            "Explain my pending jobs."
    );

    private final ApiService apiService;
    private final AuthPrefs authPrefs;
    private final ChatbotSessionStore sessionStore;
    private final Gson gson = new Gson();

    private final MutableLiveData<List<ChatMessage>> messagesLive = new MutableLiveData<>();
    private final MutableLiveData<Boolean> isLoadingLive = new MutableLiveData<>(false);
    private final MutableLiveData<String> validationEventLive = new MutableLiveData<>();

    @Inject
    public ChatbotViewModel(
            @ApplicationContext Context context,
            ApiService apiService,
            ChatbotSessionStore sessionStore
    ) {
        this.apiService = apiService;
        this.authPrefs = new AuthPrefs(context);
        this.sessionStore = sessionStore;
        syncSessionWithActiveAccount();
    }

    public LiveData<List<ChatMessage>> getMessages() {
        return messagesLive;
    }

    public LiveData<Boolean> getIsLoading() {
        return isLoadingLive;
    }

    public LiveData<String> getValidationEvent() {
        return validationEventLive;
    }

    public void clearValidationEvent() {
        validationEventLive.setValue(null);
    }

    public boolean isWorkerRole() {
        return authPrefs.isWorker();
    }

    public List<String> getSuggestedQuestions() {
        return getSuggestedQuestionsForRole(isWorkerRole());
    }

    public static List<String> getSuggestedQuestionsForRole(boolean isWorker) {
        return isWorker ? WORKER_SUGGESTIONS : CITIZEN_SUGGESTIONS;
    }

    public static String buildWelcomeMessage(boolean isWorker) {
        if (isWorker) {
            return "### SmartCity AI Assistant (Field Crew)\n\n"
                    + "I can help you stay on top of your fieldwork:\n"
                    + "- Inspect your **assigned, in-progress, and completed** jobs\n"
                    + "- Recommend which task to prioritize **first** by urgency and safety\n"
                    + "- Share **pothole repair** or **waste handling** workflow steps\n\n"
                    + "Ask in **English**, **हिन्दी**, or **मराठी**.";
        }
        return "### SmartCity AI Assistant\n\n"
                + "I can help you manage your civic reports:\n"
                + "- Check your complaint **status and assigned worker**\n"
                + "- Explain **pothole severity** and **waste categories** (`Hazardous`, `Non-Recyclable`, `Organic`, `Recyclable`)\n"
                + "- Guide you step by step through **Camera** or **Gallery** reporting\n\n"
                + "Ask in **English**, **हिन्दी**, or **मराठी**.";
    }

    /**
     * Verifies the in-memory store matches the currently logged-in account token/ID/role.
     * Clears any previous user's chat history immediately if another account signed in.
     */
    public void syncSessionWithActiveAccount() {
        String key = buildSessionKey(authPrefs.getRole(), authPrefs.getUserId(), authPrefs.getToken());
        boolean reset = sessionStore.ensureOwner(key);
        if (reset) {
            sessionStore.replaceWithWelcome(
                    ChatMessage.welcome(buildWelcomeMessage(isWorkerRole()))
            );
        }
        messagesLive.setValue(sessionStore.getMessagesSnapshot());
    }

    public static String buildSessionKey(String role, String userId, String token) {
        return (role != null ? role : "")
                + ":" + (userId != null ? userId : "")
                + ":" + (token != null ? String.valueOf(token.hashCode()) : "0");
    }

    public void clearConversation() {
        if (Boolean.TRUE.equals(isLoadingLive.getValue())) return;
        sessionStore.replaceWithWelcome(
                ChatMessage.welcome(buildWelcomeMessage(isWorkerRole()))
        );
        messagesLive.setValue(sessionStore.getMessagesSnapshot());
    }

    public void sendMessage(String rawText) {
        sendInternal(rawText, true, null);
    }

    public void retryMessage(ChatMessage errorItem) {
        if (errorItem == null || !errorItem.isRetryable()) return;
        sendInternal(errorItem.retryUserMessage, false, errorItem.id);
    }

    private void sendInternal(String rawText, boolean appendUserBubble, String removeErrorId) {
        syncSessionWithActiveAccount();

        if (Boolean.TRUE.equals(isLoadingLive.getValue())) {
            return;
        }

        String text = rawText != null ? rawText.trim() : "";
        if (text.isEmpty()) {
            validationEventLive.setValue("Please enter a message before sending.");
            return;
        }
        if (text.length() > MAX_MESSAGE_LENGTH) {
            validationEventLive.setValue(
                    "Message is too long (maximum " + MAX_MESSAGE_LENGTH + " characters)."
            );
            return;
        }

        String token = authPrefs.getToken();
        if (token == null || token.trim().isEmpty()) {
            sessionStore.addMessage(ChatMessage.error(
                    "Your session has expired. Please sign in again to continue.", text));
            messagesLive.setValue(sessionStore.getMessagesSnapshot());
            return;
        }

        if (removeErrorId != null) {
            sessionStore.removeMessageById(removeErrorId);
        }

        List<ChatRequest.Turn> historyPayload = buildHistoryBeforeNewTurn(text, appendUserBubble);

        if (appendUserBubble) {
            sessionStore.addMessage(ChatMessage.user(text));
        }
        messagesLive.setValue(sessionStore.getMessagesSnapshot());
        isLoadingLive.setValue(true);

        ChatRequest request = new ChatRequest(text, historyPayload);
        apiService.chatWithAssistant("Bearer " + token, request).enqueue(new Callback<ChatResponse>() {
            @Override
            public void onResponse(
                    @NonNull Call<ChatResponse> call,
                    @NonNull Response<ChatResponse> response
            ) {
                isLoadingLive.postValue(false);
                if (response.isSuccessful() && response.body() != null
                        && response.body().success
                        && response.body().reply != null
                        && !response.body().reply.trim().isEmpty()) {
                    sessionStore.addMessage(ChatMessage.assistant(response.body().reply.trim()));
                } else {
                    String errMsg = extractHttpError(response, text);
                    sessionStore.addMessage(ChatMessage.error(errMsg, text));
                }
                messagesLive.postValue(sessionStore.getMessagesSnapshot());
            }

            @Override
            public void onFailure(@NonNull Call<ChatResponse> call, @NonNull Throwable t) {
                isLoadingLive.postValue(false);
                String errMsg = mapNetworkError(t);
                sessionStore.addMessage(ChatMessage.error(errMsg, text));
                messagesLive.postValue(sessionStore.getMessagesSnapshot());
            }
        });
    }

    private List<ChatRequest.Turn> buildHistoryBeforeNewTurn(String currentMessage, boolean appendUserBubble) {
        List<ChatMessage> snapshot = sessionStore.getMessagesSnapshot();
        List<ChatRequest.Turn> turns = new ArrayList<>();
        for (int i = 0; i < snapshot.size(); i++) {
            ChatMessage m = snapshot.get(i);
            if (m.isWelcome) continue;
            if (!ChatMessage.ROLE_USER.equals(m.role) && !ChatMessage.ROLE_ASSISTANT.equals(m.role)) {
                continue;
            }
            // If retrying, the failed user message is already at the tail — avoid sending it twice.
            if (!appendUserBubble && i == snapshot.size() - 1
                    && ChatMessage.ROLE_USER.equals(m.role)
                    && currentMessage.equals(m.content.trim())) {
                continue;
            }
            turns.add(new ChatRequest.Turn(m.role, m.content));
        }
        if (turns.size() > MAX_HISTORY_TURNS) {
            return new ArrayList<>(turns.subList(turns.size() - MAX_HISTORY_TURNS, turns.size()));
        }
        return turns;
    }

    private String extractHttpError(Response<ChatResponse> response, String fallback) {
        int code = response.code();
        if (code == 401) {
            return "Your login session has expired. Please sign in again.";
        }
        if (code == 422) {
            return "Your message could not be validated. Please keep it concise and try again.";
        }
        try {
            if (response.errorBody() != null) {
                String raw = response.errorBody().string();
                ChatResponse parsed = gson.fromJson(raw, ChatResponse.class);
                if (parsed != null && parsed.detail != null && !parsed.detail.trim().isEmpty()) {
                    return parsed.detail.trim();
                }
            }
        } catch (IOException | RuntimeException ignored) {
        }
        if (code == 429) {
            return "Rate limit reached. Please wait a moment and tap Retry.";
        }
        if (code == 503 || code == 504) {
            return "SmartCity AI Assistant is temporarily unavailable. Please tap Retry.";
        }
        if (response.body() != null && response.body().detail != null && !response.body().detail.isEmpty()) {
            return response.body().detail;
        }
        return "Request failed (HTTP " + code + "). Please tap Retry.";
    }

    private String mapNetworkError(Throwable t) {
        if (t instanceof SocketTimeoutException) {
            return "The AI service took too long to respond. Please tap Retry.";
        }
        if (t instanceof UnknownHostException || t instanceof ConnectException) {
            return "Cannot reach the SmartCity server right now. Check your connection and tap Retry.";
        }
        return "Network unavailable or interrupted. Please check your connection and tap Retry.";
    }
}
