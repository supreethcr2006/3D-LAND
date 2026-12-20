# LandGen 3D Flutter client

The Flutter app sends geographic land boundaries to the FastAPI backend. Backend
measurements, subdivision geometry and generated GLB files are shown in the
results screen; the local planning estimator is not used as a substitute for
backend results.

## Backend API used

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
cd frontend
flutter pub get
```

Default API addresses:

- Android emulator: `http://10.0.2.2:8000`
- Windows desktop: `http://localhost:8000`
- Flutter web: `http://localhost:8000`

To override the address, provide
`--dart-define=LAND_API_BASE_URL=http://<host>:8000`. For a physical Android
device, use the development computer's LAN IP and ensure the device can reach
that port. Android's debug manifest allows cleartext HTTP for local
development; release builds keep the platform default and should use HTTPS.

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

Run Flutter quality checks from `frontend`:

```powershell
flutter analyze
flutter test
```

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
