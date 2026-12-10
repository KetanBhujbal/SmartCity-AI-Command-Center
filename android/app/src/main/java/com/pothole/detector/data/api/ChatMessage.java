package com.pothole.detector.data.api;

import java.util.UUID;

/**
 * UI & conversation item displayed inside {@code ChatbotFragment}.
 */
public class ChatMessage {

    public static final String ROLE_USER = "user";
    public static final String ROLE_ASSISTANT = "assistant";
    public static final String ROLE_ERROR = "error";

    public final String id;
    public final String role;
    public final String content;
    public final boolean isWelcome;
    public final String retryUserMessage;

    public ChatMessage(
            String id,
            String role,
            String content,
            boolean isWelcome,
            String retryUserMessage
    ) {
        this.id = id != null ? id : UUID.randomUUID().toString();
        this.role = role;
        this.content = content != null ? content : "";
        this.isWelcome = isWelcome;
        this.retryUserMessage = retryUserMessage;
    }

    public static ChatMessage user(String text) {
        return new ChatMessage(UUID.randomUUID().toString(), ROLE_USER, text, false, null);
    }

    public static ChatMessage assistant(String text) {
        return new ChatMessage(UUID.randomUUID().toString(), ROLE_ASSISTANT, text, false, null);
    }

    public static ChatMessage welcome(String text) {
        return new ChatMessage(UUID.randomUUID().toString(), ROLE_ASSISTANT, text, true, null);
    }

    public static ChatMessage error(String errorText, String retryUserMessage) {
        return new ChatMessage(UUID.randomUUID().toString(), ROLE_ERROR, errorText, false, retryUserMessage);
    }

    public boolean isRetryable() {
        return ROLE_ERROR.equals(role)
                && retryUserMessage != null
                && !retryUserMessage.trim().isEmpty();
    }
}
