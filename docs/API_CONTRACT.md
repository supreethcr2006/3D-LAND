# 3D-LAND API Contract

This document describes the routes implemented by the FastAPI backend
(`backend/app/main.py`) and the data exchanged with the geometry and graphics
modules. The examples below are **illustrative only**: measurements,
coordinates, generated identifiers, and download URLs depend on the submitted
boundary and runtime environment.

## Endpoints

| Method | Path | Request | Success |
| --- | --- | --- | --- |
| `GET` | `/` | None | `200`, backend identification JSON |
| `GET` | `/health` | None | `200`, health JSON |
| `GET` | `/ready` | None | `200` when private local project/session storage is writable; otherwise `503` |
| `POST` | `/api/v1/boundaries/validate` | JSON `BoundaryRequest` | `200`, `BoundaryValidationResult` JSON |
| `POST` | `/api/v1/boundaries/upload` | Multipart form with `file` | `200`, `BoundaryValidationResult` JSON |
| `POST` | `/api/v1/lands/classify` | JSON `LandClassificationRequest` | `200`, geometry-derived classes and features |
| `POST` | `/api/v1/lands/recommendations` | JSON `LandGenerationRequest` | `200`, classification, ranked layout alternatives, and graphics-compatible recommendation |
| `POST` | `/api/v1/lands/compare-layouts` | Local-metre land boundary and at least two layout objects | `200`, validation, metrics, and ranking |
| `POST` | `/api/v1/lands` | JSON `LandGenerationRequest` | `200`, `LandGenerationResult` JSON |
| `POST` | `/api/v1/lands/upload` | Multipart form with `file` and optional generation/subdivision fields | `200`, `LandGenerationResult` JSON |
| `POST` | `/api/v1/planning/validate-layout` | Local-metre land boundary, one layout object, optional constraints | `200`, individual rule results |
| `POST` | `/api/v1/layouts/validate-json` | Generated base or subdivision layout JSON object | `200`, validation report or `422` |
| `GET` | `/api/v1/lands/{land_id}/model` | Land ID in the path | `200`, binary GLB file |
| `GET` | `/api/v1/planning/rule-sets` | None | `200`, available rule-set identifiers |
| `GET` | `/api/v1/planning/rule-sets/{rule_set}` | Rule-set identifier | `200`, rule-set document or `404` |
| `GET` | `/api/v1/lands` | None | `200`, generated land/layout summaries |
| `GET` | `/api/v1/lands/{land_id}` | Land ID in the path | `200`, stored layout JSON or `404` |
| `GET` | `/api/v1/auth/me` | Bearer access token | `200`, authenticated profile |
| `PATCH` | `/api/v1/auth/me` | Bearer access token and profile fields | `200`, updated profile |
| `POST` | `/api/v1/projects` | Bearer access token and project details | `201`, created project |
| `GET` | `/api/v1/projects` | Bearer access token and optional pagination | `200`, only the caller's projects |
| `GET` | `/api/v1/projects/{project_id}` | Bearer access token | `200` for the owner; otherwise `404` |
| `PATCH` | `/api/v1/projects/{project_id}` | Bearer access token and fields to update | `200` for the owner; otherwise `404` |
| `DELETE` | `/api/v1/projects/{project_id}` | Bearer access token | `204` for the owner; otherwise `404` |
| `GET` | `/api/v1/projects/{project_id}/assets` | Bearer access token | `200`, completed project asset metadata |
| `GET` | `/api/v1/projects/{project_id}/assets/{asset_id}/download` | Bearer access token | `200`, authorized binary asset |
| `GET` | `/api/v1/projects/{project_id}/layouts` | Bearer access token | `200`, saved layout versions |
| `GET` | `/api/v1/projects/{project_id}/history` | Bearer access token | `200`, saved layout versions |
| `GET` | `/api/v1/projects/{project_id}/layouts/{layout_id}` | Bearer access token | `200`, saved layout JSON and generation data |
| `PATCH` | `/api/v1/projects/{project_id}/layouts/{layout_id}/select` | Bearer access token | `200`, selected completed layout |
| `GET` | `/api/v1/projects/{project_id}/layouts/{layout_id}/recommendations` | Bearer access token | `200`, persisted recommendation records |
| `GET` | `/api/v1/projects/{project_id}/layouts/{layout_id}/validations` | Bearer access token | `200`, persisted validation records |
| `GET` | `/api/v1/projects/{project_id}/layouts/{layout_id}/model` | Bearer access token | `200`, authorized GLB model |

FastAPI also provides its standard OpenAPI and interactive documentation
routes.

## Coordinate-array requests

Both JSON POST endpoints accept the same boundary fields. A generation request
can additionally include `land_id` and `name`.

| Field | Type | Required | Default / constraints |
| --- | --- | --- | --- |
| `coordinates` | Array of two-number arrays | Yes | At least four `[longitude, latitude]` pairs. Values must be finite and within EPSG:4326 longitude (`-180` to `180`) and latitude (`-90` to `90`) ranges. |
| `coordinate_system` | String | No | `"geographic"`; the only supported values are `"geographic"` and `"EPSG:4326"`. |
| `crs` | String | No | `"EPSG:4326"`; no other CRS is supported. |
| `land_id` | String or `null` | No; generation only | If omitted or `null`, the backend generates an ID. Otherwise it must start with a letter or digit and contain only letters, digits, hyphens, or underscores, up to 64 characters. It is normalized to lowercase. |
| `name` | String | No; generation only | `"Land Parcel"`; 1–200 characters. |
| `plot_width` | Number or `null` | No | Requested plot width in metres. Must be supplied together with `plot_length`. |
| `plot_length` | Number or `null` | No | Requested plot length in metres. Must be supplied together with `plot_width`. |
| `planning_mode` | String or `null` | No | Omitted or `null` preserves legacy behavior: supplied dimensions generate a manual layout; no dimensions generate only the land model. `"automatic"` derives candidate dimensions and planning profiles when dimensions are omitted. `"professional"` requires both dimensions. `"boundary_only"` explicitly generates the land model without subdivision. |
| `optimization_objective` | String | No | `"balanced_development"` (default), `"maximum_utilization"`, `"green_development"`, or `"premium_residential"`. Changes transparent objective scoring, not legal requirements. |
| `requested_plot_count` | Integer or `null` | No | Optional maximum count; the geometry engine may return fewer when the land cannot fit it. |
| `minimum_plot_count` | Integer or `null` | No | Rejects a recommendation when no candidate meets this minimum. |
| `maximum_plot_count` | Integer or `null` | No | Caps generated plot count. |
| `planning_constraints` | Object or `null` | No | Caller-supplied structural constraints; supported fields are described below. |
| `land_type` | String or `null` | No | Optional land-use category, such as `residential`. |
| `government_rule_set` | String or `null` | No | Optional identifier loaded from the server's planning-rule registry. `structural` is the built-in rule set and contains no jurisdiction-specific legal values. |
| `planning_area` | String | No | One of `unknown`, `karnataka_outside_lpa`, `bengaluru_bda_declared_lpa`, `other_declared_lpa`, or `india_central`; defaults to `unknown`. A jurisdiction-specific rule set is not applied unless its source and scope are verified and the selected area matches. |
| `min_plot_area` | Number or `null` | No | Minimum accepted plot area. |
| `max_plot_area` | Number or `null` | No | Maximum accepted plot area. |
| `road_width` | Number | No | Internal road width in metres; default `4.0`. |
| `setback_distance` | Number | No | Setback distance in metres; default `1.0`. |
| `open_space_percentage` | Number | No | Requested percentage of land remaining after road and setback reservations for a park/open-space region; `0` to `100`, default `10.0`. |
| `preferred_orientation` | String | No | `"auto"`, `"normal"`, or `"rotated"`; default `"auto"`. |
| `extrusion_height` | Number | No | Land and component extrusion height in metres; default `0.5`. |
| `building_height` | Number or `null` | No | Optional building-height extrusion above the plot height. |

Extra JSON properties are rejected. The boundary must also form a valid,
non-empty polygon with positive area. The backend passes the submitted points
to its polygon geometry implementation.

`planning_constraints` may configure `minimum_plot_width`,
`maximum_plot_width`, `minimum_plot_length`, `maximum_plot_length`,
`minimum_plot_area`, `maximum_plot_area`, `minimum_road_width`,
`minimum_setback_distance`, `minimum_buildable_area`,
`minimum_open_space_percentage`, `maximum_open_space_percentage`,
`minimum_plot_count`, `maximum_plot_count`, `require_road_access`,
`require_connected_roads`, and `road_access_tolerance`. The objective may also
be supplied as `optimization_objective` metadata. Configured failures include
individual errors and correction suggestions. These are caller-provided rules,
not default or legally approved standards. The direct plot-count fields are
also accepted for the land-generation and recommendation routes.

Automatic planning derives a bounded set of candidate plot dimensions and
road, setback, and open-space profiles from measured parcel extents when the
caller explicitly selects `planning_mode: "automatic"` and omits those inputs.
Up to 12 candidates are independently checked
against geometry and configured constraints; up to three ranked alternatives
are returned. Scale-derived candidates are explicitly labeled demonstration
heuristics and are not government rules, legal advice, or a compliance
finding. The balanced objective can use the existing ranker trained on
synthetic geometry/objective labels; other objectives use documented utility
weights and do not claim a learned model.

**Illustrative request for `POST /api/v1/boundaries/validate` or
`POST /api/v1/lands`:**

```json
{
  "coordinates": [
    [-73.99, 40.75],
    [-73.98, 40.75],
    [-73.98, 40.76],
    [-73.99, 40.76],
    [-73.99, 40.75]
  ],
  "coordinate_system": "geographic",
  "crs": "EPSG:4326",
  "land_id": "north-lot-001",
  "name": "North Lot"
}
```

`land_id` and `name` are generation-only properties; omit them for boundary
validation. The metadata properties are optional for either JSON request.

## CSV uploads

Upload routes use `multipart/form-data` with a required `file` part whose
filename ends in `.csv` (case-insensitive). The file must be UTF-8 encoded; a
UTF-8 BOM is accepted. Each CSV record must contain exactly two numeric
columns, in `longitude,latitude` order. An optional first-row header is
recognized when its two trimmed, case-insensitive values are exactly
`longitude` and `latitude`. There is no separate requirement for a filename
base name.

**Illustrative CSV file content:**

```csv
longitude,latitude
-73.99,40.75
-73.98,40.75
-73.98,40.76
-73.99,40.76
-73.99,40.75
```

`POST /api/v1/boundaries/upload` accepts only `file`.
`POST /api/v1/lands/upload` accepts the same supported generation and
subdivision fields as the JSON land request, represented as multipart text
fields. This includes `land_id`, `name`, optional plot dimensions/count limits,
`planning_mode`, `optimization_objective`, `min_plot_area`, `max_plot_area`,
road width, setback distance, open-space percentage, orientation,
extrusion/building heights, land-use metadata, and `planning_constraints`.
The latter must be a JSON-encoded object string, for example
`{"minimum_plot_count":2,"require_road_access":true}`. Invalid JSON or
constraint values return `422`.
The configured upload limit defaults to 10 MiB and can be changed with the
positive integer environment variable `MAX_UPLOAD_SIZE_BYTES`.

## Persistent project endpoints

`POST /api/v1/auth/guest` creates a local guest session, returning a short-lived
Bearer access token and a rotating refresh token. `POST /api/v1/auth/refresh`
accepts the refresh token in JSON and invalidates its previous generation.
`POST /api/v1/auth/logout` revokes the active session. `/api/v1/auth/*` profile
and `/api/v1/projects/*` routes use the local signed Bearer token. Project and
asset access is scoped to its guest owner; requests from another guest return
`404` rather than exposing resource existence.

`POST /api/v1/projects` accepts `name` (required, 1–200 characters) and
optional `description`, `location`, and `intended_land_use`. `PATCH` accepts
the same fields. A project can be renamed, but its name cannot be set to null
or blank. `GET /api/v1/projects` supports `page` (default 1) and `page_size`
(default 20, maximum 100).

`GET /api/v1/projects/{project_id}` returns the project summary, geographic
and local boundary coordinates with CRS/projection metadata, geometry
classification and metrics, planning preferences, and the latest layout
summary. Retrieve the full saved layout through
`GET /api/v1/projects/{project_id}/layouts/{layout_id}`; list versions through
`/layouts` or `/history`. Recommendations and planning validations are
available from their layout-specific subroutes.

`GET /api/v1/projects/{project_id}/assets` returns completed asset metadata
without exposing bucket names or object paths. Download a CSV or other
persisted project asset with `/assets/{asset_id}/download`; GLB models also
have the layout-specific `/model` route. These routes proxy through the
backend and do not issue public or signed Storage URLs. A failed project
deletion or storage cleanup returns an error instead of reporting success.

`GET /health` is a liveness check only. `GET /ready` verifies that the private
local project and session directories can be initialized and written. It
returns `{"status":"ready","storage":"available","database":"not_required"}`
on success or `503` when local storage is unavailable. The application does
not require or connect to a database.

## Successful responses

### Backend identification

`GET /` returns:

```json
{
  "message": "VINYASA backend is running."
}
```

### Readiness

`GET /health` is a liveness check. `GET /ready` checks writable local file
storage and reports that a database is not required.

### Health

`GET /health` returns:

```json
{
  "status": "healthy"
}
```

### Boundary validation

Both boundary-validation endpoints (JSON and CSV upload) return
`BoundaryValidationResult`:

| Field | Type | Meaning |
| --- | --- | --- |
| `area` | Number | Polygon area in square metres. |
| `perimeter` | Number | Polygon perimeter in metres. |
| `bounding_box` | Array of four numbers | Local-metre `[min_x, min_y, max_x, max_y]`. |
| `coordinate_system` | Literal string | `"local_meters"`. |
| `units` | Literal string | `"meters"`. |
| `local_coordinates` | Array of two-number arrays | Converted boundary coordinates in local metres. |
| `boundary` | Array of two-number arrays | Same local-metre coordinates as `local_coordinates`, for graphics compatibility. |
| `projection_metadata` | Object | Local CRS, geographic projection center, and translation offset needed to reverse the coordinate conversion. |

**Illustrative validation response** (example measurements and coordinates are
not guaranteed for a given input):

```json
{
  "area": 2400.0,
  "perimeter": 200.0,
  "bounding_box": [0.0, 0.0, 60.0, 40.0],
  "coordinate_system": "local_meters",
  "units": "meters",
  "local_coordinates": [
    [0.0, 0.0],
    [60.0, 0.0],
    [60.0, 40.0],
    [0.0, 40.0],
    [0.0, 0.0]
  ],
  "boundary": [
    [0.0, 0.0],
    [60.0, 0.0],
    [60.0, 40.0],
    [0.0, 40.0],
    [0.0, 0.0]
  ],
  "projection_metadata": {
    "method": "Azimuthal Equidistant",
    "source_crs": "EPSG:4326",
    "destination_crs": "<local Azimuthal Equidistant CRS>",
    "center_longitude": 0.0002695,
    "center_latitude": 0.0001812,
    "local_units": "meters",
    "origin_translation": "minimum projected X and Y shifted to zero",
    "translation_offset_meters": [-30.0, -20.0]
  }
}
```

### Land generation

`POST /api/v1/lands` and `POST /api/v1/lands/upload` return all
`BoundaryValidationResult` fields and these additional fields:

| Field | Type | Meaning |
| --- | --- | --- |
| `land_id` | String | Resolved, lowercase ID used for generated files. If not supplied, a UUID hex string is generated. |
| `name` | String | Display name. |
| `model_download_url` | String | URL for the model-download endpoint. |
| `classification` | Object | Geometry-derived shape classes, explanations, and measured features. |
| `layout` | Object or `null` | Complete subdivision layout when plot dimensions are supplied. |

When subdivision parameters are supplied, `layout` contains:

| Field | Type | Meaning |
| --- | --- | --- |
| `plots` | Array | Generated plot IDs, boundaries, dimensions, areas and perimeters. |
| `road` | Object | Road width, area and geometry. |
| `setbacks` | Object | Setback distance, area and geometry. |
| `common_areas` | Array | Allocated park/open-space polygons and areas. |
| `buildable_area` | Number | Area available after roads, setbacks and common areas. |
| `requested_open_space_percentage` | Number | Requested common-area percentage, measured against land remaining after roads and setbacks. |
| `achieved_open_space_percentage` | Number | Actual common-area geometry area divided by the same post-road, post-setback land area. |
| `open_space_base_area` | Number | Area against which requested and achieved open-space percentages are measured. |
| `selected_orientation` | String | Selected normal or rotated plot orientation. |
| `optimization_metrics` | Object | Normal and rotated candidate plot counts, areas, buildable utilization, validation status/errors, and the metrics for the selected orientation. |
| `recommendation` | Object | Transparent layout recommendation and score. |
| `ml_recommendation` | Object | Learned pairwise orientation estimate (when the provenance-validated JSON model exists), feature descriptions, model coefficients, per-candidate factors, training limitations, and legacy comparison. It is not legal validation or evidence of real-world preference quality. |
| `planning_constraint_validation` | Object | Caller-configured rule results, failures, warnings, and suggestions. |
| `government_rule_validation` | Object | Independent rule-set validation result, scope, source status, compliance status (`pass`, `fail`, or `unknown`), rule results, and whether mandatory rules were applied. Unverified or out-of-scope rules remain unknown and are never converted into guessed compliance. |
| `validation` | Object | Layout validity and validation errors. |
| `warnings` | Array | Non-fatal layout limitations, including when no plots fit or the requested open-space percentage cannot be achieved. |

Automatic orientation selection considers only independently validated normal
and 90-degree-rotated rectangular grids. When present, a pairwise logistic
ranker estimates orientation preference from candidate features; a missing
model falls back to the transparent utility ranker. The checked-in model is
trained on reproducible synthetic geometry and objective labels, not
planner-reviewed or real survey preferences. Probabilities are experimental
and do not imply legal compliance. Geometry and applicable planning rules are
checked before ranking and cannot be overridden by the model. A requested
`normal` or `rotated` orientation is honored rather than overridden by
automatic ranking.

### Classification and preview recommendations

`POST /api/v1/lands/classify` accepts the geographic boundary fields plus
optional `relative_tolerance`, `elongated_aspect_ratio`,
`complex_vertex_threshold`, `small_area_max`, and `large_area_min`. It returns
geometry-derived area, perimeter, bounding-box and minimum-rotated-rectangle
dimensions, aspect ratio, vertex count, compactness, irregularity, and
convex-hull/concavity measurements, classifications, and an explanation for
each classification. Supported classes include regular/irregular polygon,
rectangular, square, convex/concave, narrow/elongated, and complex/unusual.
`small_area` and `large_area` are only reported when the caller supplies area
thresholds; elongation and complexity cutoffs are configurable geometric
heuristics.

`POST /api/v1/lands/recommendations` accepts a land-generation request with
both `plot_width` and `plot_length`. It does not write files or generate a GLB.
The response contains the classification, selected recommendation, normal and
rotated candidate reports, configured-rule validation, warnings, and a
graphics-compatible local-metre `layout` object.

The transparent utility fallback includes its feature weights and feature
descriptions. When the checked-in pairwise model is used, the response also
includes its coefficient per feature and explains that probabilities estimate
agreement with the synthetic geometry objective only. A missing model uses the
utility fallback; an invalid or unprovenanced model is reported as an error
rather than being presented as trained.

### Planning validation and alternative comparison

`POST /api/v1/planning/validate-layout` validates one supplied layout against
its local-metre land boundary and optional `planning_constraints`.
`POST /api/v1/lands/compare-layouts` takes the same local-metre boundary and
two or more layout objects. Each alternative reports plot dimensions and
count, road, setback, open-space, plot and unused areas, utilization,
constraint violations, and any supplied ML score. Its `evaluation_score` is
the buildable-area utilization percentage; the ranking ties break by total
plot area, plot count, then lower unused area. Invalid alternatives receive no
score and are excluded from ranking. No recommended ID is returned when none
pass.
Areas are accounted for using disjoint geometric differences so overlaps
cannot be double-counted. Valid layouts are ranked by buildable-area
utilization, total plot area, plot count, then lower unused area.

`POST /api/v1/layouts/validate-json` accepts a generated single-land or
subdivision JSON document. It requires local-metre X/Y coordinates and metre
units, validates land boundary aliases, plots, roads, setbacks, common areas,
coordinate finiteness, containment, duplicate IDs, overlaps, and reported
plot-area/dimension/perimeter consistency. It returns `{"is_valid":true,...}`
for valid documents and `422` with a useful `detail` string for invalid or
inconsistent artifacts.

**Illustrative generation response** (the URL is an example):

```json
{
  "area": 2400.0,
  "perimeter": 200.0,
  "bounding_box": [0.0, 0.0, 60.0, 40.0],
  "coordinate_system": "local_meters",
  "units": "meters",
  "local_coordinates": [
    [0.0, 0.0],
    [60.0, 0.0],
    [60.0, 40.0],
    [0.0, 40.0],
    [0.0, 0.0]
  ],
  "boundary": [
    [0.0, 0.0],
    [60.0, 0.0],
    [60.0, 40.0],
    [0.0, 40.0],
    [0.0, 0.0]
  ],
  "land_id": "north-lot-001",
  "name": "North Lot",
  "model_download_url": "http://localhost:8000/api/v1/lands/north-lot-001/model"
}
```

### Model download

`GET /api/v1/lands/{land_id}/model` returns the generated file, not JSON. Its
media type is `model/gltf-binary`; its download filename is
`{land_id}_model.glb`.

## Errors and status codes

Errors raised by the API use FastAPI's JSON `detail` format. Application
`HTTPException`s have a string `detail`, for example
`{"detail":"Survey file is empty."}`. Request/model validation errors use
FastAPI's `422` validation-error detail structure (an array of validation
items); its exact contents vary with the invalid input.

| Status | When returned |
| --- | --- |
| `400 Bad Request` | An uploaded survey file is empty or contains only whitespace (a BOM alone is also empty); or a CORS preflight is rejected for an unconfigured origin. |
| `404 Not Found` | The requested model is absent, or the path `land_id` is invalid. Response detail: `"Land model not found."` |
| `409 Conflict` | A boundary JSON file or model already exists for the requested `land_id`; existing artifacts are not overwritten. |
| `413 Content Too Large` | The uploaded file exceeds `MAX_UPLOAD_SIZE_BYTES`. |
| `415 Unsupported Media Type` | The uploaded file has no filename or its filename does not end in `.csv`. |
| `422 Unprocessable Entity` | Invalid/missing request fields, unsupported CRS metadata, malformed CSV or coordinates, invalid/out-of-range polygon geometry, or an invalid generation `land_id`. |
| `500 Internal Server Error` | Graphics module setup, execution, timeout, output, or publishing failure. Custom graphics failures include a `detail` message; unexpected errors use FastAPI's generic internal-server response. |

A missing required upload field also fails request validation with `422`.
Malformed survey CSVs, invalid coordinate pairs, and invalid polygons are
reported as `422`. A request from a browser origin not allowed by the CORS
configuration receives a `400` on its preflight request; configured origins come from
`FRONTEND_ORIGINS` (default `http://localhost:5173`).

## Coordinates and geometry

The API accepts input coordinate pairs as `[longitude, latitude]` in
geographic EPSG:4326, using WGS 84. The backend validates geographic ranges
and polygon validity, requires a closed ring with at least three unique
vertices, and rejects boundaries crossing the antimeridian. It then uses a
local Azimuthal Equidistant projection in metres on the WGS 84 datum, centered
on the geographic polygon centroid. The backend shifts projected coordinates
so the minimum X and Y are zero. `projection_metadata.destination_crs` records
the local CRS and `translation_offset_meters` records the projected X/Y
offset; add that offset before applying the inverse CRS transform to recover
geographic coordinates. Returned coordinates and bounding-box values are
local metres, while `area` is square metres and `perimeter` is metres. The
output `boundary` is the same local-metre ring as `local_coordinates`.

## Frontend, backend, geometry, and graphics flow

The Flutter client in `frontend/` implements the API contract. Manual
coordinate entry and map selection send JSON to `POST /api/v1/lands`; CSV
upload sends multipart form data to `POST /api/v1/lands/upload`. The client
uses the returned backend measurements, land classification, candidate
comparison, recommendation provenance, and layout, then downloads and renders
the GLB at the returned `model_download_url`. Selecting a plot overlays its
outline using the GLB Y-up coordinate conversion. Its base API address can be
overridden with `LAND_API_BASE_URL`; see
[the frontend README](../frontend/README.md) for platform-specific defaults
and local run instructions.

On the results screen, **Validate and compare layouts** refreshes shape
classification with `POST /api/v1/lands/classify`, validates the generated
local-metre layout with `POST /api/v1/planning/validate-layout`, requests an
automatic recommendation and the other orientation with
`POST /api/v1/lands/recommendations`, then sends the generated and alternative
geometries to `POST /api/v1/lands/compare-layouts`. Rule-set controls load IDs
and details from `GET /api/v1/planning/rule-sets` and
`GET /api/v1/planning/rule-sets/{rule_set}`. These preview requests do not
create or replace GLB files; the displayed model remains the model returned by
the land-generation request.

The backend performs API parsing, request validation, and orchestration. Its
geometry code validates the polygon and uses the coordinate-conversion code
to produce local-metre boundary coordinates and measurements. Validation-only
routes return those measurements without creating graphics files.

For land-generation routes, the backend:

1. Builds a base JSON payload with `land_id`, `name`, `coordinate_system`,
   `units`, and `boundary`. When plot dimensions are supplied, it merges the
   serialized subdivision layout, retaining both `boundary` and
   `land_boundary` and adding plot, road, setback, common-area, validation,
   recommendation, and optimization data. The boundary coordinates come from
   the converted `local_coordinates`; the coordinate metadata is
   `"local_meters"` and `"meters"`.
2. Writes that JSON to `graphics-3d/samples/{land_id}.json`.
3. Starts `graphics-3d/src/main.py` as a subprocess using the backend's Python
   interpreter, passing `--input-json` with the JSON path and `--output-glb`
   with a temporary GLB output path.
4. The graphics module reads and validates the JSON file. For a subdivision
   it builds the land solid and scene surfaces from the same returned plot,
   road, setback, and common-area geometries, plus optional building
   extrusions; without a layout it builds a single land solid. It exports the
   scene in GLB's Y-up coordinate convention to the supplied output path.
5. The backend checks that the process succeeded and produced a non-empty
   file, publishes it as
   `graphics-3d/output/{land_id}_model.glb`, and returns the generation JSON
   including the API download URL. The Flutter viewer maps local metre
   coordinates to that same Y-up convention for camera framing and plot
   highlights.

The graphics module is a local CLI subprocess, not a separate HTTP service.
The API's model-download route serves the published GLB as a binary file.
