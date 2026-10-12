# 3D LAND Backend

Phase 1 FastAPI service for validating land-boundary coordinates and CSV survey
files. The API accepts EPSG:4326 coordinates in **longitude, latitude** order.
The existing geometry implementation reports planar measurements in the input
coordinate units; for EPSG:4326 these are degrees and square degrees, not
metres or square metres. No geodesic area calculation or projected CRS
conversion is performed.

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

## Run

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m uvicorn app.main:app --reload
```

Interactive API documentation is available at
<http://127.0.0.1:8000/docs>.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/` | Identifies the 3D LAND backend. |
| `GET` | `/health` | Returns the service health status. |
| `POST` | `/api/v1/boundaries/validate` | Validates a coordinate-array boundary. |
| `POST` | `/api/v1/boundaries/upload` | Uploads and validates a supported survey file. |

Coordinate validation request:

```json
{
  "coordinates": [
    [-73.99, 40.75],
    [-73.98, 40.75],
    [-73.98, 40.76],
    [-73.99, 40.76],
    [-73.99, 40.75]
  ]
}
```

Coordinates are ordered `[longitude, latitude]`; longitude must be in
`[-180, 180]` and latitude in `[-90, 90]`. At least four coordinate pairs are
required. The geometry module validates the polygon and supplies area,
perimeter, and bounding-box measurements. Because those metrics use raw input
coordinates, they are not physical area or distance measurements for
EPSG:4326.

The optional `coordinate_system` and `crs` request fields are supported for
clients that send CRS metadata. Their only supported values are
`"geographic"` (or `"EPSG:4326"` for `coordinate_system`) and `"EPSG:4326"`
for `crs`. Omitted fields default to those same values. Projected CRSs such as
EPSG:3857 are not supported; projected-coordinate input is rejected rather
than interpreted as longitude and latitude.

The response measurements retain the existing JSON fields (`area`,
`perimeter`, and `bounding_box`). The API does not perform a CRS conversion or
geodesic measurement; for EPSG:4326, area is in square degrees and perimeter
is in degrees.

Upload a CSV as multipart form field `file`. CSV is the only supported format.
Each record must contain exactly two numeric fields in longitude,latitude
order. An optional first-row header must be `longitude,latitude`, case
insensitive. UTF-8 (with an optional UTF-8 BOM) is required. Example:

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

- `400`: upload is empty.
- `413`: upload exceeds the configured size limit.
- `415`: uploaded filename does not use the supported `.csv` extension.
- `422`: malformed coordinates/CSV or invalid polygon geometry.

Error responses use FastAPI's `detail` format. The API does not expose local
file paths and does not persist uploaded files.

## Tests

```powershell
Set-Location .\backend
.\.venv\Scripts\Activate.ps1
python -m pytest -v
```
