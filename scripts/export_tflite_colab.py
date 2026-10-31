"""
Export YOLOv8n to TFLite using Google Colab (Windows-compatible workaround).

INSTRUCTIONS:
1. Go to https://colab.research.google.com
2. Click File → New Notebook
3. Paste this entire script into a code cell
4. Click Run (▶)
5. Wait ~2 minutes — a download prompt will appear for pothole_yolov8.tflite
6. Copy the downloaded file to:
   android/app/src/main/assets/pothole_yolov8.tflite
7. Rebuild the APK: .\\gradlew.bat assembleDebug
"""

# ── CELL 1: Install dependencies ─────────────────────────────────────────────
# !pip install -q ultralytics onnx2tf tensorflow

# ── CELL 2: Download YOLOv8n.pt and export ───────────────────────────────────
from ultralytics import YOLO
from pathlib import Path

# Load the base YOLOv8n COCO model (replace with your trained .pt path if you have one)
model = YOLO("yolov8n.pt")   # Downloads automatically on Colab

# Export to TFLite (works on Linux/Colab, NOT on Windows)
model.export(format="tflite", imgsz=640)

# Find the exported file
tflite_files = list(Path(".").rglob("*.tflite"))
print("TFLite files found:", tflite_files)

# Rename to the name the Android app expects
import shutil
if tflite_files:
    src = tflite_files[0]
    dst = Path("pothole_yolov8.tflite")
    shutil.copy2(src, dst)
    size = dst.stat().st_size / 1024 / 1024
    print(f"✅ Exported: {dst} ({size:.1f} MB)")

# ── CELL 3: Download from Colab ───────────────────────────────────────────────
from google.colab import files
files.download("pothole_yolov8.tflite")
# A file download prompt appears in your browser
