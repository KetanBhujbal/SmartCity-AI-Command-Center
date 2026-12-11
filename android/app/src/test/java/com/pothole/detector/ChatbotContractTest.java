package com.pothole.detector;

import com.google.gson.Gson;
import com.google.gson.GsonBuilder;
import com.pothole.detector.data.api.ChatMessage;
import com.pothole.detector.data.api.ChatRequest;
import com.pothole.detector.data.api.ChatResponse;
import com.pothole.detector.ui.chatbot.ChatMarkdownFormatter;
import com.pothole.detector.ui.chatbot.ChatbotSessionStore;
import com.pothole.detector.ui.chatbot.ChatbotViewModel;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.junit.Test;
import static org.junit.Assert.*;

/**
 * Unit tests for Phase 8 SmartCity AI Assistant Android DTOs, role prompts, and account isolation.
 */
public class ChatbotContractTest {

    private final Gson gson = new GsonBuilder().create();

    @Test
    public void chatRequestAndResponse_serializeAsExpected() {
        ChatRequest req = new ChatRequest(
                "What is my complaint status?",
                Collections.singletonList(new ChatRequest.Turn("user", "Hi"))
        );
        String reqJson = gson.toJson(req);
        assertTrue(reqJson.contains("\"message\":\"What is my complaint status?\""));
        assertTrue(reqJson.contains("\"conversation_history\""));
        assertFalse(reqJson.contains("api_key"));

        String respJson = "{"
                + "\"reply\":\"Complaint #ABCD1234 is assigned.\","
                + "\"success\":true,"
                + "\"role\":\"citizen\","
                + "\"model\":\"openai/gpt-oss-120b\""
                + "}";
        ChatResponse res = gson.fromJson(respJson, ChatResponse.class);
        assertTrue(res.success);
        assertEquals("citizen", res.role);
        assertEquals("Complaint #ABCD1234 is assigned.", res.reply);
        assertNull(res.errorCode);
    }

    @Test
    public void suggestedQuestions_matchCitizenAndWorkerSpecs() {
        List<String> citizen = ChatbotViewModel.getSuggestedQuestionsForRole(false);
        assertEquals(Arrays.asList(
                "What is my complaint status?",
                "Show my pending complaints.",
                "How do I report a pothole?",
                "Explain waste categories."
        ), citizen);

        List<String> worker = ChatbotViewModel.getSuggestedQuestionsForRole(true);
        assertEquals(Arrays.asList(
                "Show my assigned tasks.",
                "Which task should I complete first?",
                "How do I complete a complaint?",
                "Explain my pending jobs."
        ), worker);
    }

    @Test
    public void chatbotSessionStore_clearsHistoryOnAccountSwitchAndLogout() {
        ChatbotSessionStore store = new ChatbotSessionStore();
        String keyUser1 = ChatbotViewModel.buildSessionKey("user", "u1", "tok1");
        assertTrue(store.ensureOwner(keyUser1));
        store.addMessage(ChatMessage.user("Show my pending complaints."));
        assertEquals(1, store.getMessagesSnapshot().size());

        // Same user navigates back and re-opens chatbot -> preserved
        assertFalse(store.ensureOwner(keyUser1));
        assertEquals(1, store.getMessagesSnapshot().size());

        // Different account signs in -> automatically cleared
        String keyWorker1 = ChatbotViewModel.buildSessionKey("worker", "w1", "tok2");
        assertTrue(store.ensureOwner(keyWorker1));
        assertTrue(store.getMessagesSnapshot().isEmpty());

        // Sign out clears messages completely
        store.addMessage(ChatMessage.user("Show my assigned tasks."));
        store.clear();
        assertTrue(store.getMessagesSnapshot().isEmpty());
    }

    @Test
    public void markdownFormatter_normalizesTablesCodeFencesHtmlAndUnicode() {
        String raw = "### Status Summary\n"
                + "| Field | Value |\n"
                + "| :--- | :--- |\n"
                + "| ID | `#A1B2` |\n"
                + "| Status | **Assigned** |\n\n"
                + "<script>alert(1)</script><br>Check **मराठी** & **हिन्दी** updates.\n"
                + "```text\nunclosed fence";
        String cleaned = ChatMarkdownFormatter.normalizeForMobile(raw);
        assertFalse(cleaned.contains("| :--- |"));
        assertFalse(cleaned.contains("<script>"));
        assertTrue(cleaned.contains("### Status Summary"));
        assertTrue(cleaned.contains("- ID · Value: `#A1B2`"));
        assertTrue(cleaned.contains("- Status · Value: **Assigned**"));
        assertTrue(cleaned.contains("मराठी"));
        assertTrue(cleaned.contains("हिन्दी"));
        assertTrue(cleaned.endsWith("```"));
    }

    @Test
    public void welcomeMessage_containsStructuredMarkdownAndLanguages() {
        String citizenWelcome = ChatbotViewModel.buildWelcomeMessage(false);
        assertTrue(citizenWelcome.contains("### SmartCity AI Assistant"));
        assertTrue(citizenWelcome.contains("- Check your complaint"));
        assertTrue(citizenWelcome.contains("`Hazardous`"));
        assertTrue(citizenWelcome.contains("हिन्दी"));
        assertTrue(citizenWelcome.contains("मराठी"));

        String workerWelcome = ChatbotViewModel.buildWelcomeMessage(true);
        assertTrue(workerWelcome.contains("### SmartCity AI Assistant (Field Crew)"));
        assertTrue(workerWelcome.contains("**pothole repair**"));
        assertTrue(workerWelcome.contains("**waste handling**"));
    }
}
