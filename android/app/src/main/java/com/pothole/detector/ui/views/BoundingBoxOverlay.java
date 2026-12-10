package com.pothole.detector.ui.views;

import android.content.Context;
import android.graphics.*;
import android.net.Uri;
import android.util.AttributeSet;
import android.view.View;
import androidx.annotation.Nullable;
import com.pothole.detector.data.detector.BoundingBox;
import com.pothole.detector.data.detector.DetectionResult;
import java.io.IOException;
import java.io.InputStream;
import java.util.Collections;
import java.util.List;

/**
 * Custom View that draws bounding boxes over the detected image.
 * Rendered directly on Canvas — no Compose needed.
 */
public class BoundingBoxOverlay extends View {
    private Bitmap imageBitmap;
    private List<BoundingBox> boxes = Collections.emptyList();

    private final Paint boxPaint = new Paint();
    private final Paint labelBg = new Paint();
    private final Paint labelText = new Paint();

    public BoundingBoxOverlay(Context ctx) { super(ctx); init(); }
    public BoundingBoxOverlay(Context ctx, @Nullable AttributeSet attrs) { super(ctx, attrs); init(); }
    public BoundingBoxOverlay(Context ctx, @Nullable AttributeSet attrs, int defStyle) {
        super(ctx, attrs, defStyle); init();
    }

    private void init() {
        boxPaint.setStyle(Paint.Style.STROKE);
        boxPaint.setStrokeWidth(4f);
        boxPaint.setAntiAlias(true);

        labelBg.setStyle(Paint.Style.FILL);
        labelBg.setAntiAlias(true);

        labelText.setColor(Color.WHITE);
        labelText.setTextSize(32f);
        labelText.setTypeface(Typeface.DEFAULT_BOLD);
        labelText.setAntiAlias(true);
    }

    public boolean setImageUri(Uri uri, Context ctx) {
        if (uri == null || ctx == null) {
            imageBitmap = null;
            invalidate();
            return false;
        }
        try (InputStream is = ctx.getContentResolver().openInputStream(uri)) {
            if (is == null) {
                imageBitmap = null;
                invalidate();
                return false;
            }
            imageBitmap = BitmapFactory.decodeStream(is);
            invalidate();
            return imageBitmap != null;
        } catch (Exception e) {
            imageBitmap = null;
            invalidate();
            return false;
        }
    }

    public void setImageBitmap(@Nullable Bitmap bitmap) {
        imageBitmap = bitmap;
        invalidate();
    }

    public void setDetectionResult(DetectionResult result) {
        this.boxes = result != null ? result.boxes : Collections.emptyList();
        invalidate();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (imageBitmap == null) return;

        int vw = getWidth(), vh = getHeight();
        // Draw scaled image
        RectF dst = fitCenter(imageBitmap.getWidth(), imageBitmap.getHeight(), vw, vh);
        canvas.drawBitmap(imageBitmap, null, dst, null);

        float drawW = dst.width(), drawH = dst.height();
        float offX = dst.left, offY = dst.top;

        for (BoundingBox box : boxes) {
            // Choose colour by area ratio
            int color;
            float area = box.getAreaRatio();
            if (area < 0.05f)      color = Color.parseColor("#22C55E");
            else if (area < 0.15f) color = Color.parseColor("#F59E0B");
            else                   color = Color.parseColor("#EF4444");

            float l = offX + box.left  * drawW;
            float t = offY + box.top   * drawH;
            float r = offX + box.right * drawW;
            float b = offY + box.bottom * drawH;

            boxPaint.setColor(color);
            canvas.drawRect(l, t, r, b, boxPaint);

            // Corner accents
            float cs = 20f;
            canvas.drawLine(l, t, l + cs, t, boxPaint);
            canvas.drawLine(l, t, l, t + cs, boxPaint);
            canvas.drawLine(r - cs, t, r, t, boxPaint);
            canvas.drawLine(r, t, r, t + cs, boxPaint);
            canvas.drawLine(l, b - cs, l, b, boxPaint);
            canvas.drawLine(l, b, l + cs, b, boxPaint);
            canvas.drawLine(r - cs, b, r, b, boxPaint);
            canvas.drawLine(r, b - cs, r, b, boxPaint);

            // Label background + text
            String label = String.format("%s %.0f%%", box.label, box.confidence * 100);
            float textW = labelText.measureText(label);
            labelBg.setColor(color);
            canvas.drawRect(l, t - 42f, l + textW + 12f, t, labelBg);
            canvas.drawText(label, l + 6f, t - 10f, labelText);
        }
    }

    private RectF fitCenter(int bw, int bh, int vw, int vh) {
        float scale = Math.min((float) vw / bw, (float) vh / bh);
        float w = bw * scale, h = bh * scale;
        return new RectF((vw - w) / 2f, (vh - h) / 2f,
                (vw + w) / 2f, (vh + h) / 2f);
    }
}
