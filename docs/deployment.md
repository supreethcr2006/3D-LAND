# VINYASA deployment

The backend is a FastAPI container and keeps project records, generated layouts,
session profiles, and its signing key in file storage. No database is required.
The deployment must mount durable private storage at `/app/data`; an ephemeral
container filesystem will lose projects and guest sessions when the service is
replaced.

## Backend service

Build from the repository root using the included `Dockerfile`. The image
contains the backend, graphics modules, ML source, and the JSON model files
loaded by the recommendation code. The server listens on the host-provided
`PORT` (defaults to `8000`).

Configure these environment variables on the host:

| Variable | Required value |
| --- | --- |
| `PORT` | Usually assigned by the host. The image defaults to `8000`. |
| `FRONTEND_ORIGINS` | Comma-separated, exact HTTPS origins of the deployed web app. Do not use `*`. |
| `APP_DATA_DIR` | Leave as `/app/data` when mounting the durable volume there. |

Wait for `GET /ready` to return `200` with `"status": "ready"` and storage
available. `GET /health` checks process health only; it does not confirm that
the durable file store can be written.

Render's free web services use ephemeral storage and cannot retain project
files or guest-session keys across restarts. A production Render deployment
therefore requires a paid web service with a persistent disk mounted at
`/app/data`. No paid service or disk should be created without explicit
authorization.

## Web and Android clients

Build the web client only after the backend has a verified HTTPS URL:

```powershell
Set-Location frontend
flutter build web --release `
  --dart-define=LAND_API_ENV=production `
  --dart-define=LAND_API_BASE_URL=https://<deployed-backend-host>
```

Set `FRONTEND_ORIGINS` to the exact origin serving this build, then verify the
web app can create a guest session, generate a boundary/layout, retrieve a
saved project, and download its GLB from the deployed backend.

The Android manifest already grants Internet access and the network-security
configuration rejects cleartext traffic. After the same HTTPS backend has
passed the web and API checks, build Android with the same API configuration:

```powershell
Set-Location frontend
flutter build apk --release `
  --dart-define=LAND_API_ENV=production `
  --dart-define=LAND_API_BASE_URL=https://<deployed-backend-host>
```

Do not use localhost, a laptop/private-network address, or a development
backend URL in either production build.

## Remaining host-dependent steps

1. Select an authorized host that supports a container backend and durable
   private storage.
2. Deploy the backend image, set the environment variables above, and attach
   the persistent volume at `/app/data`.
3. Configure the deployed web origin in `FRONTEND_ORIGINS`; deploy the Flutter
   static build with the resulting HTTPS API URL.
4. Verify `/ready`, guest auth, project persistence across a backend restart,
   layout/model download, and the web workflow.
5. Only then create and verify the production Android APK.

No public URL is recorded here because no hosting provider or deployed service
has been selected.
