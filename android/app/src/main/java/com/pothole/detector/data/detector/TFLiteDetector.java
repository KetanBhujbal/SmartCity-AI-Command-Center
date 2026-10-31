package com.pothole.detector.data.detector;

import android.content.Context;
import dagger.hilt.android.qualifiers.ApplicationContext;
import android.graphics.Bitmap;
import android.util.Log;
import org.tensorflow.lite.Interpreter;
import java.io.FileInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.MappedByteBuffer;
import java.nio.channels.FileChannel;
import java.util.ArrayList;
import java.util.List;
import javax.inject.Inject;
import javax.inject.Singleton;

/**
 * TFLite YOLOv8 pothole inference engine.
 *
 * Includes two-layer validation to prevent false positives:
 *   1. Road-scene check  — rejects images that don't look like roads
 *   2. Confidence filter — only accepts detections above CONF_THRESHOLD
 *
 * Confirmed model specs (pothole_yolov8.tflite):
 *   Input:  [1, 3, 640, 640]  float32  channels-first CHW
 *   Output: [1, 84, 8400]     float32  attribs-first (4 bbox + 80 classes)
 */
@Singleton
public class TFLiteDetector {
    private static final String TAG = "TFLiteDetector";
    private static final int INPUT_SIZE = 640;

    // ── Thresholds ────────────────────────────────────────────────────────────
    // 0.35 = strict; COCO model max score on pothole image was only 0.14,
    // so this effectively blocks the COCO model unless it's very confident.
    // After training a real pothole model, lower this back to 0.25.
    private static final float CONF_THRESHOLD = 0.35f;
    private static final float IOU_THRESHOLD  = 0.45f;

    private final Context context;
    private Interpreter interpreter;
    private boolean isPlaceholder = true;
    private boolean inputChannelsFirst = false;
    private int numAttribs = 84;
    private int numAnchors = 8400;

    @Inject
    public TFLiteDetector(@ApplicationContext Context context) {
        this.context = context;
        loadModel();
    }

    // ── Model loading ─────────────────────────────────────────────────────────

    private void loadModel() {
        if (loadModelFile("pothole_yolov8.tflite")) {
            isPlaceholder = false;
            Log.i(TAG, "Loaded pothole_yolov8.tflite");
            detectModelLayout();
            return;
        }
        if (loadModelFile("yolov8n.tflite")) {
            isPlaceholder = true;
            Log.w(TAG, "Using placeholder yolov8n.tflite");
            detectModelLayout();
        } else {
            Log.e(TAG, "No TFLite model found in assets!");
        }
    }

    private void detectModelLayout() {
        if (interpreter == null) return;
        int[] inShape  = interpreter.getInputTensor(0).shape();
        int[] outShape = interpreter.getOutputTensor(0).shape();

        // Input: [1,3,H,W]=CHW  or  [1,H,W,3]=HWC
        inputChannelsFirst = (inShape.length >= 4 && inShape[1] == 3);

        // Output: whichever of dim1/dim2 is larger = numAnchors
        if (outShape.length >= 3) {
            int d1 = outShape[1], d2 = outShape[2];
            if (d1 > d2) { numAnchors = d1; numAttribs = d2; }
            else         { numAttribs = d1; numAnchors = d2; }
        }
        Log.d(TAG, String.format("Layout: input=%s  output=[%d attribs × %d anchors]  classes=%d",
                inputChannelsFirst ? "CHW" : "HWC", numAttribs, numAnchors, numAttribs - 4));
    }

    private boolean loadModelFile(String filename) {
        try {
            MappedByteBuffer buf = loadMappedBuffer(filename);
            Interpreter.Options opts = new Interpreter.Options();
            opts.setNumThreads(4);
            interpreter = new Interpreter(buf, opts);
            return true;
        } catch (Exception e) {
            Log.d(TAG, "Cannot load " + filename + ": " + e.getMessage());
            return false;
        }
    }

    private MappedByteBuffer loadMappedBuffer(String filename) throws IOException {
        android.content.res.AssetFileDescriptor fd = context.getAssets().openFd(filename);
        FileInputStream fis = new FileInputStream(fd.getFileDescriptor());
        FileChannel ch = fis.getChannel();
        return ch.map(FileChannel.MapMode.READ_ONLY, fd.getStartOffset(), fd.getDeclaredLength());
    }

    // ── Main detection ────────────────────────────────────────────────────────

    public DetectionResult detect(Bitmap sourceBitmap) {
        if (interpreter == null) {
            Log.e(TAG, "No interpreter loaded");
            return DetectionResult.empty();
        }

        // ── Step 1: Road-scene validation ──────────────────────────────────
        if (!isRoadScene(sourceBitmap)) {
            Log.d(TAG, "Road-scene check FAILED — not a road image, returning 0 detections");
            return DetectionResult.empty();
        }
        Log.d(TAG, "Road-scene check PASSED");

        // ── Step 2: Run TFLite inference ───────────────────────────────────
        long start = System.currentTimeMillis();

        Bitmap scaled = Bitmap.createScaledBitmap(sourceBitmap, INPUT_SIZE, INPUT_SIZE, true);
        int[] pixels = new int[INPUT_SIZE * INPUT_SIZE];
        scaled.getPixels(pixels, 0, INPUT_SIZE, 0, 0, INPUT_SIZE, INPUT_SIZE);

        ByteBuffer input = ByteBuffer.allocateDirect(4 * INPUT_SIZE * INPUT_SIZE * 3)
                .order(ByteOrder.nativeOrder());

        if (inputChannelsFirst) {
            // [1, 3, H, W] — write full R plane, then G, then B
            for (int px : pixels) input.putFloat(((px >> 16) & 0xFF) / 255.0f);
            for (int px : pixels) input.putFloat(((px >> 8)  & 0xFF) / 255.0f);
            for (int px : pixels) input.putFloat(( px        & 0xFF) / 255.0f);
        } else {
            // [1, H, W, 3] — interleaved R, G, B
            for (int px : pixels) {
                input.putFloat(((px >> 16) & 0xFF) / 255.0f);
                input.putFloat(((px >> 8)  & 0xFF) / 255.0f);
                input.putFloat(( px        & 0xFF) / 255.0f);
            }
        }
        input.rewind();

        // Output always read as [attribs × anchors]
        float[][][] output = new float[1][numAttribs][numAnchors];
        interpreter.run(input, output);
        long ms = System.currentTimeMillis() - start;

        // Debug: max score seen
        float maxScore = 0f;
        for (int c = 4; c < numAttribs; c++)
            for (int i = 0; i < numAnchors; i++)
                if (output[0][c][i] > maxScore) maxScore = output[0][c][i];
        Log.d(TAG, String.format("Max score: %.3f (threshold=%.2f) | %dms", maxScore, CONF_THRESHOLD, ms));

        // ── Step 3: Parse detections ───────────────────────────────────────
        List<BoundingBox> boxes = parseOutput(output[0]);
        Log.d(TAG, "Final detections after NMS: " + boxes.size());

        return new DetectionResult(boxes, ms,
                sourceBitmap.getWidth(), sourceBitmap.getHeight(), isPlaceholder);
    }

    // ── Road-scene validator ──────────────────────────────────────────────────

    /**
     * Strict road/pavement scene validator.
     *
     * A genuine road image must pass ALL of these:
     *   1. Not too bright       (rejects laptop screens, white walls, sky)
     *   2. Low colour saturation (roads are grey/brown, not vivid)
     *   3. Many grey-neutral pixels (road asphalt: R ≈ G ≈ B within ±25)
     *   4. Dark/medium bottom half (road surface is in lower portion of frame)
     *   5. Not uniform single colour (rules out solid-colour test images)
     *
     * The model will return 0 potholes for any image that fails this check.
     */
    private boolean isRoadScene(Bitmap bmp) {
        // Downsample to 80×80 for fast, representative pixel analysis
        final int S = 80;
        Bitmap small = Bitmap.createScaledBitmap(bmp, S, S, true);
        int[] pixels = new int[S * S];
        small.getPixels(pixels, 0, S, 0, 0, S, S);

        int total      = S * S;
        int brightCount   = 0;  // very bright (screens, paper) brightness > 210
        int greyCount     = 0;  // grey-neutral pixels (asphalt): |R-G|<25 & |G-B|<25 & |R-B|<25
        int darkMidCount  = 0;  // dark-to-medium in bottom 60% (road surface)
        float totalSat    = 0f;
        int   rSum = 0, gSum = 0, bSum = 0;

        int bottomStart = (int)(S * 0.40f) * S; // bottom 60% of image
        int bottomPixels = total - bottomStart;

        for (int i = 0; i < total; i++) {
            int px = pixels[i];
            int r  = (px >> 16) & 0xFF;
            int g  = (px >> 8)  & 0xFF;
            int b  =  px        & 0xFF;

            int brightness = (r + g + b) / 3;
            rSum += r; gSum += g; bSum += b;

            if (brightness > 210) brightCount++;

            // Grey-neutral: all channels close together → asphalt/concrete
            int rg = Math.abs(r - g);
            int gb = Math.abs(g - b);
            int rb = Math.abs(r - b);
            if (rg < 30 && gb < 30 && rb < 30 && brightness < 210) greyCount++;

            // Bottom 60% dark-medium (20..180 brightness = road, not bright sky/screen)
            if (i >= bottomStart && brightness > 20 && brightness < 185) darkMidCount++;

            // Saturation
            int maxC = Math.max(r, Math.max(g, b));
            int minC = Math.min(r, Math.min(g, b));
            totalSat += (maxC == 0) ? 0f : (maxC - minC) / (float) maxC;
        }

        float brightRatio    = brightCount   / (float) total;
        float greyRatio      = greyCount     / (float) total;
        float darkMidRatio   = darkMidCount  / (float) bottomPixels;
        float avgSat         = totalSat      / total;

        // Colour variance: uniform solid colour images (test cards) have near-zero variance
        float rMean = rSum / (float) total;
        float gMean = gSum / (float) total;
        float bMean = bSum / (float) total;
        float varSum = 0f;
        for (int px : pixels) {
            float dr = ((px >> 16) & 0xFF) - rMean;
            float dg = ((px >> 8)  & 0xFF) - gMean;
            float db = ( px        & 0xFF) - bMean;
            varSum += dr*dr + dg*dg + db*db;
        }
        float colourVariance = varSum / total; // needs to be > ~200 for a real scene

        Log.d(TAG, String.format(
            "Scene → bright=%.2f grey=%.2f darkMid=%.2f sat=%.2f var=%.0f",
            brightRatio, greyRatio, darkMidRatio, avgSat, colourVariance));

        // ── Rule 1: Reject very bright images (screens, white walls, paper) ──
        if (brightRatio > 0.40f) {
            Log.d(TAG, "REJECT: too bright (" + brightRatio + ")");
            return false;
        }

        // ── Rule 2: Reject vivid/colourful images (not a grey road) ──────────
        if (avgSat > 0.40f) {
            Log.d(TAG, "REJECT: too colourful (sat=" + avgSat + ")");
            return false;
        }

        // ── Rule 3: Reject uniform/solid-colour images ────────────────────────
        if (colourVariance < 150f) {
            Log.d(TAG, "REJECT: uniform colour (var=" + colourVariance + ")");
            return false;
        }

        // ── Rule 4: Require significant grey-neutral pixel ratio ──────────────
        // Roads are grey (asphalt) or beige (concrete). Non-road images rarely
        // have > 35% neutral-grey pixels.
        if (greyRatio < 0.35f) {
            Log.d(TAG, "REJECT: not enough grey pixels (greyRatio=" + greyRatio + ")");
            return false;
        }

        // ── Rule 5: Require dark-to-medium pixels in bottom 60% ─────────────
        // Road surfaces fill the lower portion; sky/screens fill upper portion.
        if (darkMidRatio < 0.45f) {
            Log.d(TAG, "REJECT: bottom half not road-like (darkMidRatio=" + darkMidRatio + ")");
            return false;
        }

        Log.d(TAG, "ACCEPT: road scene confirmed");
        return true;
    }

    // ── Parse TFLite output ───────────────────────────────────────────────────

    private List<BoundingBox> parseOutput(float[][] raw) {
        // raw is [numAttribs][numAnchors] (attribs-first layout)
        List<BoundingBox> candidates = new ArrayList<>();
        int numClasses = numAttribs - 4;

        for (int i = 0; i < numAnchors; i++) {
            float cx = raw[0][i];
            float cy = raw[1][i];
            float w  = raw[2][i];
            float h  = raw[3][i];

            // Best class score
            float maxConf = 0f;
            int   maxCls  = 0;
            for (int c = 0; c < numClasses; c++) {
                float score = raw[4 + c][i];
                if (score > maxConf) { maxConf = score; maxCls = c; }
            }
            if (maxConf < CONF_THRESHOLD) continue;

            float left   = Math.max(0f, Math.min(1f, (cx - w / 2f) / INPUT_SIZE));
            float top    = Math.max(0f, Math.min(1f, (cy - h / 2f) / INPUT_SIZE));
            float right  = Math.max(0f, Math.min(1f, (cx + w / 2f) / INPUT_SIZE));
            float bottom = Math.max(0f, Math.min(1f, (cy + h / 2f) / INPUT_SIZE));

            // For pothole_yolov8.tflite (repurposed COCO): label all as "pothole"
            // For real trained model (1 class): also "pothole"
            String label = !isPlaceholder ? "pothole" : cocoLabel(maxCls);
            candidates.add(new BoundingBox(left, top, right, bottom, maxConf, label));
        }
        return nms(candidates);
    }

    // ── NMS ───────────────────────────────────────────────────────────────────

    private List<BoundingBox> nms(List<BoundingBox> boxes) {
        boxes.sort((a, b) -> Float.compare(b.confidence, a.confidence));
        List<BoundingBox> result = new ArrayList<>();
        boolean[] suppressed = new boolean[boxes.size()];
        for (int i = 0; i < boxes.size(); i++) {
            if (suppressed[i]) continue;
            result.add(boxes.get(i));
            for (int j = i + 1; j < boxes.size(); j++) {
                if (!suppressed[j] && iou(boxes.get(i), boxes.get(j)) > IOU_THRESHOLD)
                    suppressed[j] = true;
            }
        }
        return result;
    }

    private float iou(BoundingBox a, BoundingBox b) {
        float il = Math.max(a.left, b.left), it = Math.max(a.top, b.top);
        float ir = Math.min(a.right, b.right), ib = Math.min(a.bottom, b.bottom);
        float inter = Math.max(0, ir - il) * Math.max(0, ib - it);
        float union = a.getWidth() * a.getHeight() + b.getWidth() * b.getHeight() - inter;
        return union == 0 ? 0 : inter / union;
    }

    // ── COCO labels ───────────────────────────────────────────────────────────

    private String cocoLabel(int idx) {
        String[] labels = {"person","bicycle","car","motorcycle","airplane","bus","train","truck",
                "boat","traffic light","fire hydrant","stop sign","parking meter","bench",
                "bird","cat","dog","horse","sheep","cow","elephant","bear","zebra","giraffe",
                "backpack","umbrella","handbag","tie","suitcase","frisbee","skis","snowboard",
                "sports ball","kite","baseball bat","baseball glove","skateboard","surfboard",
                "tennis racket","bottle","wine glass","cup","fork","knife","spoon","bowl",
                "banana","apple","sandwich","orange","broccoli","carrot","hot dog","pizza",
                "donut","cake","chair","couch","potted plant","bed","dining table","toilet",
                "tv","laptop","mouse","remote","keyboard","cell phone","microwave","oven",
                "toaster","sink","refrigerator","book","clock","vase","scissors","teddy bear",
                "hair drier","toothbrush"};
        return (idx >= 0 && idx < labels.length) ? labels[idx] : "object";
    }
}
