# Firebase Cloud Messaging setup

Push delivery uses the FCM HTTP v1 API from the FastAPI server. Notification history stays in PostgreSQL. The phone apps and the admin dashboard read that history even when push is not configured yet.

Do not commit `google-services.json` or the service-account JSON. Both are listed in `.gitignore`.

FCM itself is no-cost. This project does not enable BigQuery, Cloud Functions, or other Google Cloud products. An FCM HTTP 200 means Google accepted the message. It does not prove the phone displayed it. The admin notification row shows that difference in `push_status`.

## 1. Firebase project

1. Open [Firebase Console](https://console.firebase.google.com/) and create a project, or use an existing one.
2. Add one Android app with package name `com.pothole.detector`. The user and worker screens are in this same app. The backend stores `app_type` as `user` or `worker`.
3. Download `google-services.json` and place it at:

   `android/app/google-services.json`

4. In Firebase, open Project settings → Service accounts → Generate new private key.
5. Save that file outside the git repo, for example:

   `C:\secrets\pothole-firebase-adminsdk.json`

6. In Google Cloud Console, confirm the Firebase Cloud Messaging API is enabled for that project. That API is the no-cost FCM API. Do not enable a paid messaging product.

## 2. Backend environment

Add these lines to `backend/.env`. Use the path from step 5. Do not paste the private key into source files.

```
FIREBASE_SERVICE_ACCOUNT_PATH=C:\secrets\pothole-firebase-adminsdk.json
FIREBASE_PROJECT_ID=your-firebase-project-id
```

`FIREBASE_PROJECT_ID` is optional when the JSON already contains `project_id`.

Restart the API:

```powershell
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Startup adds the delivery columns. If FCM is not configured, new notifications are still stored and `push_status` is `skipped`.

The legacy `FIREBASE_SERVER_KEY` value is no longer used.

## 3. Android rebuild

After `google-services.json` is in place:

```powershell
cd android
.\deploy.ps1
```

The Gradle build then compiles the Firebase Messaging service. Without that JSON file, the app still builds and shows notification history, but it cannot obtain a device token.

On Android 13 or newer, allow notifications when the app asks.

Signing in registers the token with `POST /api/v1/notifications/device-token`. Signing out deactivates only that device. Another signed-in phone keeps its own token.

## 4. What each part does

| Piece | Role |
| --- | --- |
| PostgreSQL `notifications` | History, read state, and push outcome |
| FCM HTTP v1 | Push to Android when a token is active |
| `/ws/notifications` | Live update while the app or admin dashboard is open |
| Notification bell | Opens history and shows the unread count |

Opening the app loads unread history, including notifications created while the phone was offline. If FCM had already accepted the message, Google can deliver it when the phone reconnects. That delivery is not recorded as confirmed unless a later telemetry product is added.
