# 3D LAND Backend

FastAPI service for validating EPSG:4326 land boundaries, converting them to a
local metre-based coordinate system, and generating downloadable 3D GLB models.

## Setup on Windows PowerShell

From the repository root:

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pip install -e ..\ml
```

If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that PowerShell
window, then activate the environment.

The backend runs the graphics CLI with the same Python interpreter, so the
backend requirements include the mesh-generation dependencies.

## Run

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

Interactive API documentation is available at
<http://127.0.0.1:8000/docs>.

## Flutter API connection

The Flutter client reads `LAND_API_BASE_URL` as a compile-time value. Its
default is `http://localhost:8000` for web/desktop and
`http://10.0.2.2:8000` for the Android emulator. For local Flutter web
development, use the backend's default CORS origin and a fixed web port:

Terminal 1 (backend):

```sh
cd backend
FRONTEND_ORIGINS=http://localhost:5173 python -m uvicorn app.main:app --reload
```

Terminal 2 (Flutter web):

```sh
cd frontend
flutter run -d chrome --web-port 5173 \
  --dart-define=LAND_API_BASE_URL=http://localhost:8000
```

For deployment or a physical device, set `LAND_API_BASE_URL` to a URL reachable
from that client and configure the backend's comma-separated
`FRONTEND_ORIGINS` to the exact browser origin(s). Use HTTPS for deployed
clients. Generation, regeneration, and GLB download requests use these API
responses; request failures are displayed rather than replaced with sample
results.

## Workflow and coordinate conventions

### Layout recommendation and planning rules

The backend compares normal and 90-degree-rotated layouts with a transparent
multi-objective utility ranker. It considers plot utilization, road-area
efficiency, requested open-space fit, requested plot-count achievement, plot
dimension suitability, boundary fit, and layout compactness. This is a
deterministic heuristic, not a trained ML model. Supervised training is
withheld because the available synthetic labels reproduce the legacy
plot-count rule instead of representing reviewed layout preferences.

Each candidate is independently checked by the backend geometry validator and
the planning-rule validator before it can be ranked. The ranker cannot override
invalid geometry or verified, applicable mandatory rules. Run the synthetic
comparison and training-readiness report from the repository root:

```powershell
python ml/evaluation/evaluate_model.py
python ml/training/train_layout_model.py
```

The synthetic comparison is not evidence of real-world preference quality or
government compliance. The legacy NumPy model and synthetic dataset are
retained for comparison but are not used in recommendations.

The built-in `structural` rule set contains no jurisdiction-specific legal
values. The backend registry separates Karnataka outside declared LPAs,
Bengaluru/BDA declared LPAs, other declared LPAs, and India-wide central
references. All remain unverified until official, authority-reviewed rule data
is supplied. The provided technical PDF is retained as a reference document,
not as an official-source override. Unverified rules are not treated as
mandatory.

Input coordinates are `[longitude, latitude]` pairs in EPSG:4326. The backend
validates the polygon, converts it using a local Azimuthal Equidistant
projection, shifts the local coordinates so the minimum X and Y are zero, and
calculates area, perimeter, and bounding box in metres (area in square metres).
The graphics module receives the same converted boundary with
`coordinate_system: "local_meters"` and `units: "meters"`; it does not repeat
geographic boundary validation.

The existing validation-only endpoints remain available and do not generate
files:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Identifies the backend. |
| `GET` | `/health` | Returns the service health status. |
| `POST` | `/api/v1/boundaries/validate` | Validates and measures a coordinate-array boundary. |
| `POST` | `/api/v1/boundaries/upload` | Parses and validates a survey CSV. |

Use the land endpoints to validate and generate a model in one request:

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/lands` | Validates a coordinate-array boundary and generates its GLB model. |
| `POST` | `/api/v1/lands/upload` | Parses a CSV, validates the boundary, and generates its GLB model. |
| `GET` | `/api/v1/lands/{land_id}/model` | Downloads the generated GLB model. |

### Coordinate-array generation

```json
{
  "coordinates": [
    [-73.99, 40.75],
    [-73.98, 40.75],
    [-73.98, 40.76],
    [-73.99, 40.76],
    [-73.99, 40.75]
  ],
  "land_id": "north-lot-001",
  "name": "North Lot"
}
```

`land_id` and `name` are optional. If omitted, the ID is generated and the name
defaults to `"Land Parcel"`. A supplied ID must start with a letter or digit
and contain only letters, digits, hyphens, or underscores (up to 64
characters); it is normalized to lowercase. Existing IDs are not overwritten.

The response contains the same boundary measurements and local coordinates as
the validation endpoint, plus `land_id`, `name`, and `model_download_url`.
Download the model by issuing a `GET` request to that URL.

The generated JSON is stored as
`graphics-3d/samples/<land_id>.json`; the GLB is stored as
`graphics-3d/output/<land_id>_model.glb`. The API returns a download endpoint,
not an absolute filesystem path.

### CSV generation

Upload a `.csv` file as multipart form field `file`. Optional multipart fields
`land_id` and `name` have the same behavior as the coordinate-array request.
Each CSV record must contain exactly two numeric fields in
`longitude,latitude` order. An optional first-row header must be
`longitude,latitude`, case insensitive. UTF-8 (with an optional UTF-8 BOM) is
required. Example:

```csv
longitude,latitude
-73.99,40.75
-73.98,40.75
-73.98,40.76
-73.99,40.76
-73.99,40.75
```

The default maximum upload size is 10 MiB. Configure it with the positive
integer environment variable `MAX_UPLOAD_SIZE_BYTES`. Allowed browser origins
are configured with comma-separated `FRONTEND_ORIGINS`; by default the
development origin `http://localhost:5173` is allowed.

## Errors

- `400`: uploaded survey file is empty.
- `409`: the requested `land_id` already has a boundary or model.
- `413`: upload exceeds the configured size limit.
- `415`: uploaded filename does not use the supported `.csv` extension.
- `422`: malformed coordinates/CSV, unsafe `land_id`, or invalid polygon.
- `500`: graphics module is unavailable or model generation fails.
- `404`: requested model does not exist.

Error responses use FastAPI's `detail` format. Invalid boundaries do not
create graphics files, and responses do not expose local filesystem paths.

## Tests

From the repository root, run either suite with its explicit test directory:

```powershell
python -m pytest -q backend/tests
python -m pytest -q graphics-3d/tests
```

The root `pytest.ini` also discovers both suites when running:

```powershell
python -m pytest -q
```

Use the project's existing Python environment with the backend development
dependencies installed before running the tests.
