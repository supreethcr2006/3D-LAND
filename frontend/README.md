# LandGen 3D Flutter client

The Flutter app sends geographic land boundaries to the FastAPI backend. Backend
measurements, subdivision geometry and generated GLB files are shown in the
results screen; the local planning estimator is not used as a substitute for
backend results.

## Backend API integration

The client uses these existing routes:

- `POST /api/v1/lands` with JSON containing `coordinates` (longitude, latitude
  pairs in EPSG:4326), `coordinate_system`, `crs`, `name`, `plot_width`,
  `plot_length`, `road_width`, `setback_distance`, `open_space_percentage`,
  `preferred_orientation`, and `extrusion_height`.
- `POST /api/v1/lands/upload` as multipart form data containing `file`, `name`,
  `plot_width`, `plot_length`, `road_width`, `setback_distance`,
  `open_space_percentage`, `preferred_orientation`, and `extrusion_height`.
  The uploaded content is normalized to a `longitude,latitude` header and a
  closed boundary ring; it is still validated by the backend CSV parser.
- `POST /api/v1/lands/classify` refreshes the geometry-derived classification
  for geographic coordinates.
- `POST /api/v1/lands/recommendations` requests automatic or
  orientation-specific previews without creating files.
- `POST /api/v1/planning/validate-layout` validates the generated local-metre
  layout and optional configurable constraints.
- `POST /api/v1/lands/compare-layouts` ranks the generated layout against the
  other orientation using actual backend-generated preview geometries.
- `GET /api/v1/planning/rule-sets` and
  `GET /api/v1/planning/rule-sets/{rule_set}` populate the rule-set picker and
  display each selected rule set's backend status and details. An unverified
  rule set is not presented as legally binding.
- The generation response contains backend `area`, `perimeter`,
  `local_coordinates`, `land_id`, `name`, `model_download_url`, and `layout`.
  It also contains geometry-derived land `classification` metrics and
  explanations. Layout output includes actual plot boundaries, dimensions and
  areas; roads, common areas and setbacks; orientation candidates and their
  validation/area metrics; and the selected recommendation when available.
- The result screen displays the returned classification, candidate comparison,
  planning-rule validation, and recommendation provenance. A trained ranker
  explicitly identifies its synthetic training objective and limitations;
  heuristic fallback scores are not described as model predictions.
- `GET {model_download_url}` downloads the GLB. The Flutter app reads the URL
  from the response, validates the binary GLB signature, then renders those
  bytes in the 3D view. Plot selection overlays use the same local-metre to
  GLB Y-up conversion as the exported model, so outlines align with plot
  surfaces.
- The results screen's **Validate and compare layouts** action calls the live
  classification, validation, recommendation, and comparison routes. It
  reports backend errors and does not replace the generated GLB with a preview.
- The dashboard loads the signed-in user's saved projects from
  `GET /api/v1/projects`. Opening a project restores its saved geographic
  boundary, planning preferences, latest completed layout, and model URL
  through the existing project and layout routes.
- Saved project cards can export the latest GLB through the authenticated
  project asset list/download routes and export the saved layout JSON through
  the authenticated saved-layout route. The platform save dialog lets the user
  choose the destination. Project ownership is enforced by the backend; the
  client does not access Supabase storage directly.

The full source contract, including error statuses, is in
[`../docs/API_CONTRACT.md`](../docs/API_CONTRACT.md).

## Run locally

Start the backend from the repository root in PowerShell:

```powershell
python -m pip install -r backend/requirements.txt
python -m uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000
```

In another terminal:

```powershell
Set-Location frontend
flutter pub get
```

Default API addresses:

- Android emulator: `http://10.0.2.2:8000`
- Windows desktop: `http://localhost:8000`
- Flutter web: `http://localhost:8000`

To override the address, provide
`--dart-define=LAND_API_BASE_URL=http://<host>:8000`. For a physical Android
device, use the development computer's LAN IP and ensure the device can reach
that port; do **not** use `localhost` or the emulator-only `10.0.2.2` address
on the phone. For example:

```powershell
flutter run -d <android-device-id> --dart-define=LAND_API_BASE_URL=http://192.168.1.25:8000
```

For a hosted backend, use its HTTPS URL:

```powershell
flutter build apk --dart-define=LAND_API_BASE_URL=https://api.example.com
```

Android's debug manifest allows cleartext HTTP for local development; release
builds keep the platform default and should use HTTPS.

The backend's default browser CORS origin is `http://localhost:5173`. Run web
at that origin, or set `FRONTEND_ORIGINS` on the backend to the exact origin
used by the browser:

```powershell
flutter run -d chrome --web-port=5173
```

Example native runs:

```powershell
flutter run -d windows --dart-define=LAND_API_BASE_URL=http://localhost:8000
flutter run -d <android-emulator-id>
```

Run the opt-in live-backend integration test after starting FastAPI:

```powershell
flutter test --dart-define=LAND_API_INTEGRATION_URL=http://127.0.0.1:8000 test/land_backend_integration_test.dart
```

## Complete workflow

1. Run the backend and confirm `http://localhost:8000/health` returns
   `{"status":"healthy"}`.
2. In Flutter, create a land by entering at least three boundary corners as
   `longitude,latitude` pairs, selecting the map and tapping/draggable corners,
   or choosing a CSV file. CSV coordinates must be EPSG:4326 longitude then
   latitude; the previous local `X,Y` sample format is not accepted as
   geographic data.
3. Enter plot dimensions and planning requirements and choose **Generate
   Layout**. The client calls the appropriate generation endpoint and displays
   backend measurements and layout data.
4. Rotate the model by dragging, zoom with the scroll/pinch gesture, pan with
   the viewer controls/gestures, and use the reset button to restore the
   initial view.
5. Edit planning requirements in the result view and regenerate. A new
   backend-generated land ID/model URL replaces the previous result; each
   generated model is fetched from that new URL.
6. Return to the dashboard's **Your Workspace** section to reopen a saved
   project or save its latest GLB and layout JSON to a chosen location.

Run Flutter quality checks from `frontend`:

```powershell
flutter analyze --no-fatal-infos lib test
flutter test
```

Target `lib` and `test` explicitly so a local `frontend/flutter` SDK checkout
does not add its own fixture files to application analysis.

Run backend tests from the repository root:

```powershell
python -m pytest backend/tests
```

## Viewer notes

The viewer uses `three_js`, which supports GLB loading and orbit controls on
Android, Windows, and web among its listed targets. Its WebGL backend requires
the `gles_bindings.js` loader script included in `web/index.html`. Plot cards are selectable and draw a temporary outline over the selected plot
while highlighting its details. The overlay does not recolor or replace the
GLB's generated materials.
