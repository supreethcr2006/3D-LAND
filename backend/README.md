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

The backend compares normal and 90-degree-rotated layouts after independent
geometry and configured-constraint validation. The checked-in pairwise
logistic ranker estimates orientation from layout features and was trained on
reproducible synthetic geometry/objective labels. Its holdout metrics measure
agreement with that synthetic objective only, not planner-reviewed preferences
or real-world suitability. If the JSON model is missing, a transparent utility
ranker is used; an invalid model fails explicitly. Neither ranker can override
geometry or mandatory planning rules.

Train and evaluate the model from the repository root:

```powershell
py -3.12 ml/training/train_layout_model.py --samples 500 --seed 2026 --epochs 1200
```

The run creates a train/test-separated synthetic CSV, JSON model, and
evaluation report under `ml/`. Training requires the backend geometry
dependencies and does not use or overwrite the legacy NumPy model/data.
Synthetic results are not evidence of real-world preference quality or
government compliance.

Land classification is derived from the validated polygon: area and perimeter,
axis-aligned and minimum-rotated-rectangle dimensions, regularity, rectangular
and square shape, convexity/concavity, aspect ratio, compactness, vertex count,
and holes. Parcel size labels are emitted only when the caller provides area
thresholds. Every emitted class includes its geometric explanation.

Subdivision places complete rectangular plots inside the remaining buildable
geometry, after roads, setbacks, and requested common areas are reserved. It
tries the normal and 90-degree-rotated plot dimensions, validates each
candidate, and ranks only candidates that pass configured constraints. It is
not a general polygon tessellator; difficult irregular parcels can legitimately
have unused area or no feasible plots.

Layout comparison reports disjoint road, setback, open-space, plot, and unused
areas. Its numeric evaluation score is buildable-area utilization percentage.
Valid alternatives are ranked by that score, then total plot area, plot count,
and lower unused area. Invalid alternatives remain visible in reports but are
never recommended.

The backend also exposes preview recommendations, configurable planning
validation, and alternative layout comparison. Their request and response contracts are documented in
[`docs/API_CONTRACT.md`](../docs/API_CONTRACT.md).

When `planning_mode: "automatic"` is selected and plot dimensions are omitted,
the backend explores up to 12 geometry-derived candidates and returns up to three
ranked alternatives. These scale-derived dimensions and profiles are
demonstration heuristics, not government requirements or compliance findings.
`professional` mode requires caller-supplied plot dimensions;
`boundary_only` generates a land model without subdivision. Selectable
objectives adjust ranking weights and do not claim legal or planner-reviewed
suitability.

The built-in `structural` rule set contains no jurisdiction-specific legal
values. The backend registry separates Karnataka outside declared LPAs,
Bengaluru/BDA declared LPAs, other declared LPAs, and India-wide central
references. All remain unverified until official, authority-reviewed rule data
is supplied. The provided technical PDF is retained as a reference document,
not as an official-source override. Unverified rules are not treated as
mandatory.

Input coordinates are `[longitude, latitude]` pairs in EPSG:4326 and must form
a closed, valid ring with at least three unique vertices. The backend rejects
out-of-range coordinates and antimeridian-crossing boundaries, converts the
polygon using a local Azimuthal Equidistant projection centered on its
geographic centroid, then shifts local coordinates so the minimum X and Y are
zero. The response includes the local CRS and translation offset needed to
reverse the conversion. Area, perimeter, and bounding-box measurements are in
metres (area in square metres). The graphics module receives the same
converted boundary with `coordinate_system: "local_meters"` and
`units: "meters"`; it does not repeat geographic boundary validation.

The `preferred_orientation: "auto"` option compares normal and 90-degree
rotated dimensions for each candidate. Automatic mode derives candidate
dimensions from measured parcel extents; professional mode uses dimensions
from the caller. Neither mode infers jurisdictional planning constraints or
claims legal compliance.

The existing validation-only endpoints remain available and do not generate
files:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Identifies the backend. |
| `GET` | `/health` | Liveness check. |
| `GET` | `/ready` | Checks that private local session and project storage is writable. |
| `POST` | `/api/v1/boundaries/validate` | Validates and measures a coordinate-array boundary. |
| `POST` | `/api/v1/boundaries/upload` | Parses and validates a survey CSV. |
| `POST` | `/api/v1/lands/classify` | Classifies land geometry and returns measured shape features. |
| `POST` | `/api/v1/lands/recommendations` | Previews ranked geometry-validated subdivision alternatives, generating bounded candidates when dimensions are omitted, without persisting artifacts. |
| `POST` | `/api/v1/planning/validate-layout` | Validates one local-metre layout against caller-configured structural constraints. |
| `POST` | `/api/v1/layouts/validate-json` | Validates a generated base or subdivision JSON artifact. |
| `POST` | `/api/v1/lands/compare-layouts` | Compares, validates, and ranks multiple local-metre alternatives. |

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

Generated artifacts use `coordinate_system: "local_meters"`,
`coordinate_order: "x_y"`, and `units: "meters"`. Subdivision JSON includes
both `boundary` and `land_boundary`, plot IDs and boundaries, dimensions,
areas and perimeters, road and setback GeoJSON geometries, common-area
polygons, building/extrusion heights, validation reports, and optimization
metrics. `/api/v1/layouts/validate-json` validates this document contract and
rejects duplicate plots, invalid coordinates, outside-boundary plots,
overlaps, incorrect dimensions/areas, and unsupported metadata.

Representative artifacts can be regenerated through the real API workflow:

```powershell
python backend/scripts/generate_layout_samples.py
```

The script calls `POST /api/v1/lands` for regular, irregular, and road/open-
space layouts, then copies the actual graphics JSON into
`backend/sample_data/` and reports the generated GLB paths. These samples are
generated by the backend and graphics implementation, not manually fabricated.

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

## Local guest sessions and project files

The current application does not use Supabase, PostgreSQL, SQLAlchemy,
Alembic, or cloud Storage at runtime. Historical migration files are retained
for reference only and are not part of startup or test requirements.

The backend creates anonymous local guest identities at
`POST /api/v1/auth/guest`. It signs short-lived access tokens and rotating
refresh tokens with a key stored in the private data directory. The Flutter
app stores the session in its credential store and sends the access token as a
Bearer token. Project manifests, boundary/analysis/planning JSON, layout
revisions, survey CSVs, and GLB assets are persisted under
`APP_DATA_DIR/projects/<owner-id>/<project-id>/`. Authorization is checked on
every project and asset route; another guest receives `404` for resources it
does not own.

The default data directory is `<repository-root>/data`, ignored by Git. Keep
it on a user-private local disk, do not place it inside `frontend/build/web`,
and back it up separately if project recovery matters. Clearing it deletes
local projects and invalidates guest sessions. Local guest identities are not
cloud accounts and do not synchronize across machines.

The backend does not load or inspect legacy database/Supabase credentials from
the repository `.env`. Flutter needs only the backend URL:

```powershell
Set-Location .\frontend
flutter build web --release `
  --dart-define=LAND_API_BASE_URL=http://127.0.0.1:8000
```

Configure `FRONTEND_ORIGINS` to the exact browser origin when using a
non-default port. Defaults include localhost ports 5173–5175.

### Persistence and integration tests

Run local persistence/API tests and the Flutter tests with:

```powershell
python -m pytest backend\tests -q
Set-Location .\frontend
flutter test
flutter analyze
```

The Flutter live-backend integration test is opt-in. Set
`LAND_API_INTEGRATION_URL` to a running backend to execute it. Persistence
tests use temporary directories and do not access the default user data
directory.
