package com.pothole.detector.ui.chatbot;

import com.pothole.detector.data.api.ChatMessage;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import javax.inject.Inject;
import javax.inject.Singleton;

/**
 * In-memory conversation store scoped to the active authenticated account session.
 * Preserves messages across screen rotations and fragment back-navigation, while clearing
 * immediately on sign-out or account/role change.
 */
@Singleton
public class ChatbotSessionStore {

    private String ownerSessionKey = "";
    private final List<ChatMessage> messages = new ArrayList<>();

    @Inject
    public ChatbotSessionStore() {
    }

    /**
     * Ensures stored messages belong to {@code sessionKey}; clears them if the account changed.
     *
     * @return true if the session was reset (new account or previously cleared).
     */
    public synchronized boolean ensureOwner(String sessionKey) {
        String normalized = sessionKey != null ? sessionKey : "";
        if (!normalized.equals(ownerSessionKey)) {
            ownerSessionKey = normalized;
            messages.clear();
            return true;
        }
        return messages.isEmpty();
    }

    public synchronized List<ChatMessage> getMessagesSnapshot() {
        return Collections.unmodifiableList(new ArrayList<>(messages));
    }

    public synchronized void addMessage(ChatMessage msg) {
        if (msg != null) {
            messages.add(msg);
        }
    }

    public synchronized void removeMessageById(String messageId) {
        if (messageId == null) return;
        for (int i = messages.size() - 1; i >= 0; i--) {
            if (messageId.equals(messages.get(i).id)) {
                messages.remove(i);
            }
        }
    }

    public synchronized void replaceWithWelcome(ChatMessage welcomeMessage) {
        messages.clear();
        if (welcomeMessage != null) {
            messages.add(welcomeMessage);
        }
    }

    public synchronized void clear() {
        ownerSessionKey = "";
        messages.clear();
    }
}
