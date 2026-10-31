# Android — Pothole Detector App

## Quick Start

### 1. Add the TFLite model
```bash
# From project root — run the export script (requires ultralytics):
python scripts/export_tflite.py
# This places yolov8n.tflite in android/app/src/main/assets/
```

### 2. Configure local.properties
Edit `android/local.properties`:
```properties
sdk.dir=C\:\\Users\\ASUS\\AppData\\Local\\Android\\Sdk
MAPS_API_KEY=YOUR_KEY_HERE    # Get from console.cloud.google.com
```

### 3. Build
```bash
cd android
./gradlew assembleDebug
```

### 4. Run on emulator
```bash
# Start emulator (API 36)
android emulator start <AVD_name>
# Then:
./gradlew installDebug
# Or use Android Studio
```

### 5. Backend URL
The app connects to `http://10.0.2.2:8000/` (emulator) or set your LAN IP in `app/build.gradle.kts`:
```kotlin
buildConfigField("String", "BASE_URL", "\"http://192.168.x.x:8000/\"")
```

## Architecture

```
com.pothole.detector/
├── MainActivity.kt           ← Single activity + Hilt entry point
├── PotholeApplication.kt     ← Hilt @HiltAndroidApp
├── data/
│   ├── api/                  ← Retrofit (FastAPI backend)
│   ├── detector/             ← TFLite YOLOv8 inference
│   ├── local/                ← Room database (history)
│   ├── location/             ← FusedLocationProviderClient (real GPS)
│   └── repository/           ← PotholeRepository (orchestration)
├── di/                       ← Hilt modules
├── navigation/               ← NavHost + BottomBar
├── ui/
│   ├── components/           ← Reusable chips, cards
│   ├── screens/              ← 9 Compose screens
│   └── theme/                ← Dark MaterialTheme
└── viewmodels/               ← 4 ViewModels (MVVM)
```

## Screens

| Screen | Purpose |
|--------|---------|
| Home | Dashboard with Camera/Gallery/History/Map/GPS |
| Camera | CameraX live preview + capture |
| Gallery | System image picker |
| Detect | Loading: GPS + TFLite inference |
| DetectionResult | Image + bbox overlay + metrics + submit |
| Location | Real GPS readout with live updates |
| History | Room DB list of all detections |
| Details | Full detail for one detection |
| Map | Google Maps with backend report markers |

## Notes

- **No fake GPS**: Uses `FusedLocationProviderClient` — real device GPS only.
- **No fake AI**: TFLite runs real inference — results depend on the model quality.
- **Placeholder model**: `yolov8n.tflite` (COCO) is shown with ⚠️ banner until replaced.
- **Backend**: FastAPI at `/api/v1/reports/` — see `backend/` for setup.
