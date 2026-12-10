package com.pothole.detector.data.api;

import com.google.gson.annotations.SerializedName;
import java.util.List;

/**
 * Request body for POST /api/v1/chatbot/chat.
 * Identity and role are strictly derived from the Authorization Bearer token on the backend.
 */
public class ChatRequest {

    @SerializedName("message")
    public final String message;

    @SerializedName("conversation_history")
    public final List<Turn> conversationHistory;

    public ChatRequest(String message, List<Turn> conversationHistory) {
        this.message = message;
        this.conversationHistory = conversationHistory;
    }

    public static class Turn {
        @SerializedName("role")
        public final String role;

        @SerializedName("content")
        public final String content;

        public Turn(String role, String content) {
            this.role = role;
            this.content = content;
        }
    }
}
