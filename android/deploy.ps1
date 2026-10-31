# deploy.ps1 - Build, Install, and Launch the Pothole Detector app
# Run from: android\ directory
# Usage:  .\deploy.ps1

$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"

# Gradle outputs to C:\AndroidBuilds (custom buildDir) — fall back to default if not found
$apkPrimary  = "C:\AndroidBuilds\pothole\app\outputs\apk\debug\app-debug.apk"
$apkFallback = "app\build\outputs\apk\debug\app-debug.apk"
$apk = if (Test-Path $apkPrimary) { $apkPrimary } else { $apkFallback }

Write-Host ""
Write-Host "Building APK..." -ForegroundColor Cyan
.\gradlew.bat assembleDebug
if ($LASTEXITCODE -ne 0) { Write-Host "Build FAILED!" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "Checking connected devices..." -ForegroundColor Cyan
& $adb devices

Write-Host ""
Write-Host "Installing APK..." -ForegroundColor Cyan
& $adb install -r $apk
if ($LASTEXITCODE -ne 0) { Write-Host "Install FAILED! Is USB debugging enabled?" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "Launching app..." -ForegroundColor Cyan
& $adb shell am start -n "com.pothole.detector/.ui.auth.AuthActivity"

Write-Host ""
Write-Host "Done! App is running on your phone." -ForegroundColor Green
