package com.pothole.detector.ui.chatbot;

import android.content.Context;
import android.graphics.Typeface;
import android.text.Spanned;
import android.text.method.ArrowKeyMovementMethod;
import android.widget.TextView;
import androidx.annotation.NonNull;
import androidx.annotation.Nullable;
import androidx.core.content.ContextCompat;
import com.pothole.detector.R;
import io.noties.markwon.AbstractMarkwonPlugin;
import io.noties.markwon.Markwon;
import io.noties.markwon.MarkwonConfiguration;
import io.noties.markwon.SoftBreakAddsNewLinePlugin;
import io.noties.markwon.core.CorePlugin;
import io.noties.markwon.core.MarkwonTheme;
import java.util.ArrayList;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * Safe mobile Markdown rendering and normalization for SmartCity AI Assistant bubbles.
 * Supports headings, bold/italic, bullets, numbered lists, inline code, and Devanagari Unicode,
 * while disabling HTML/remote image plugins and converting wide Markdown tables cleanly.
 */
public final class ChatMarkdownFormatter {

    private static final Pattern BR_TAG = Pattern.compile("(?i)<br\\s*/?>");
    private static final Pattern HTML_TAG = Pattern.compile("</?[a-zA-Z][^>]*>");
    private static final Pattern TABLE_SEP_ROW = Pattern.compile("^\\s*\\|?[\\s:\\-]+(\\|[\\s:\\-]+)+\\|?\\s*$");
    private static final Pattern EXCESS_NEWLINES = Pattern.compile("\\n{3,}");

    private ChatMarkdownFormatter() {}

    @NonNull
    public static Markwon createMarkwon(@NonNull Context context) {
        final Context appCtx = context.getApplicationContext();
        final int accentColor = ContextCompat.getColor(appCtx, R.color.accent_text);
        final int codeBg = ContextCompat.getColor(appCtx, R.color.surface_elevated);
        final float density = appCtx.getResources().getDisplayMetrics().density;

        return Markwon.builderNoCore(appCtx)
                .usePlugin(CorePlugin.create())
                .usePlugin(SoftBreakAddsNewLinePlugin.create())
                .usePlugin(new AbstractMarkwonPlugin() {
                    @Override
                    public void configureTheme(@NonNull MarkwonTheme.Builder builder) {
                        builder
                                .headingBreakHeight(0)
                                .headingTextSizeMultipliers(new float[]{1.24f, 1.16f, 1.09f, 1.04f, 1.0f, 0.96f})
                                .headingTypeface(Typeface.DEFAULT_BOLD)
                                .bulletWidth(Math.round(5f * density))
                                .blockMargin(Math.round(8f * density))
                                .codeBackgroundColor(codeBg)
                                .codeTextSize(Math.round(13f * appCtx.getResources().getDisplayMetrics().scaledDensity))
                                .listItemColor(accentColor)
                                .thematicBreakHeight(Math.round(1f * density));
                    }

                    @Override
                    public void configureConfiguration(@NonNull MarkwonConfiguration.Builder builder) {
                        // Disable clickable external link navigation so TextView text selection works safely.
                        builder.linkResolver((view, link) -> {});
                    }
                })
                .build();
    }

    /**
     * Normalizes raw AI Markdown for narrow mobile cards and strips unsafe/unsupported HTML tags
     * or malformed unclosed code fences before parsing.
     */
    @NonNull
    public static String normalizeForMobile(@Nullable String raw) {
        if (raw == null || raw.trim().isEmpty()) {
            return "";
        }

        String normalized = raw.replace("\r\n", "\n").replace("\r", "\n");
        normalized = BR_TAG.matcher(normalized).replaceAll("\n");
        normalized = HTML_TAG.matcher(normalized).replaceAll("");
        normalized = convertPipeTablesToBullets(normalized);
        normalized = closeUnbalancedCodeFences(normalized);
        normalized = EXCESS_NEWLINES.matcher(normalized).replaceAll("\n\n").trim();
        return normalized;
    }

    /**
     * Converts any legacy Markdown tables into compact bullet lines readable on narrow phone screens.
     */
    @NonNull
    static String convertPipeTablesToBullets(@NonNull String input) {
        String[] lines = input.split("\n", -1);
        StringBuilder out = new StringBuilder(input.length());
        for (int i = 0; i < lines.length; i++) {
            String line = lines[i];
            if (isPipeTableRow(line)) {
                List<String> block = new ArrayList<>();
                while (i < lines.length && isPipeTableRow(lines[i])) {
                    block.add(lines[i]);
                    i++;
                }
                i--;
                boolean hasSeparator = false;
                for (String bLine : block) {
                    if (TABLE_SEP_ROW.matcher(bLine).matches()) {
                        hasSeparator = true;
                        break;
                    }
                }
                if (hasSeparator && block.size() >= 2) {
                    appendMobileTableRows(out, block);
                } else {
                    for (String bLine : block) {
                        out.append(bLine).append('\n');
                    }
                }
            } else {
                out.append(line).append('\n');
            }
        }
        return out.toString();
    }

    private static boolean isPipeTableRow(@NonNull String line) {
        String t = line.trim();
        return t.startsWith("|") && t.indexOf('|', 1) > 1;
    }

    private static void appendMobileTableRows(@NonNull StringBuilder out, @NonNull List<String> rows) {
        List<String> headers = null;
        for (String row : rows) {
            if (TABLE_SEP_ROW.matcher(row).matches()) {
                continue;
            }
            List<String> cells = splitTableCells(row);
            if (cells.isEmpty()) continue;
            if (headers == null) {
                headers = cells;
                continue;
            }
            out.append("- ");
            for (int c = 0; c < cells.size(); c++) {
                if (c > 0) out.append(" · ");
                String val = cells.get(c);
                if (c < headers.size() && !headers.get(c).isEmpty() && c > 0) {
                    out.append(headers.get(c)).append(": ").append(val);
                } else {
                    out.append(val);
                }
            }
            out.append('\n');
        }
    }

    @NonNull
    private static List<String> splitTableCells(@NonNull String row) {
        String trimmed = row.trim();
        if (trimmed.startsWith("|")) trimmed = trimmed.substring(1);
        if (trimmed.endsWith("|")) trimmed = trimmed.substring(0, trimmed.length() - 1);
        String[] parts = trimmed.split("\\|", -1);
        List<String> cells = new ArrayList<>(parts.length);
        for (String p : parts) {
            String cell = p.trim();
            if (!cell.isEmpty()) {
                cells.add(cell);
            }
        }
        return cells;
    }

    @NonNull
    static String closeUnbalancedCodeFences(@NonNull String input) {
        Matcher m = Pattern.compile("(?m)^```").matcher(input);
        int count = 0;
        while (m.find()) {
            count++;
        }
        if (count % 2 != 0) {
            return input + "\n```";
        }
        return input;
    }

    public static void bindMarkdown(
            @Nullable Markwon markwon,
            @NonNull TextView target,
            @Nullable String rawContent
    ) {
        String safeText = normalizeForMobile(rawContent);
        if (markwon == null) {
            target.setText(safeText);
            target.setTextIsSelectable(true);
            return;
        }
        try {
            Spanned spanned = markwon.toMarkdown(safeText);
            markwon.setParsedMarkdown(target, spanned);
            target.setTextIsSelectable(true);
            target.setMovementMethod(ArrowKeyMovementMethod.getInstance());
        } catch (Throwable t) {
            target.setText(safeText);
            target.setTextIsSelectable(true);
        }
    }
}
