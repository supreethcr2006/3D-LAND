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

## Workflow and coordinate conventions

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

Install the test dependencies in the backend environment:

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q tests
```

The backend integration tests run the graphics CLI and verify the generated
GLB. To run the graphics CLI tests separately:

```powershell
Set-Location .\graphics-3d
python -m pytest -q tests\test_main.py
```
