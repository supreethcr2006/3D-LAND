# LANDGEN 3D Graphics — Phase 3 Integration Handoff

## Status

Phase 3 graphics implementation is ready for integration review. The handoff
describes the implementation currently in `src/plot_generator.py`, the camera
utilities, README, samples, tests, and the advanced Blender validation output.
An actual backend-generated layout has been passed through the Phase 3
generator, GLB reload, browser viewer, and Blender. The backend model route
now dispatches valid plot layouts to the Phase 3 generator while retaining
legacy generation for boundary-only and global-height Phase 2 inputs.

## Implemented graphics capabilities

- Validated local-metre input for single-land and multi-plot generation.
- Land, regular/irregular plot, boundary, road, shared-area, setback, and
  buildable-area meshes.
- Building extrusion, plot/buildable/setback containment checks, overlap
  checks, multiple floors, physical internal floor slabs, and flat/gable/hip
  roofs.
- Optional sampled terrain, clipped to the land boundary, with elevation
  draping for generated scene meshes.
- Connected road networks, including centerline/width input and elevation
  separation.
- Deterministic category PBR materials, per-object colors, and optional
  `render_materials` overrides, optional local image textures, generated UVs,
  and embedded GLB image data.
- Interactive browser-based GLB viewer with camera controls, model reload,
  error reporting, and selection/inspection for plots, buildings, roads, and
  shared areas.
- Conservative mesh cleanup, fitted orthographic inspection views, Blender
  render workflow, and validated GLB export.

## Buildings, floors, slabs, and roofs

Buildings are separate scene meshes named by `building_id`. A footprint must
be contained by its uniquely assigned plot and the land boundary. Where
provided, it must also fit within the intersection of its plot and
`buildable_geometry`; positive-area overlap with either configured setback
zone is rejected. Buildings may not overlap other plots, roads, shared areas,
or other buildings. Missing optional buildable/setback geometries do not add
restrictions.

Legacy buildings with only `height` use the single-extrusion generation path.
Floor-configured buildings have visible wall-floor divisions and separate
watertight slab meshes at internal floor elevations. A building with `N`
floors produces `N - 1` inset slabs named
`<building_id>_FLOOR_<nn>_SLAB`. Floor count, floor height, and total height
can differ between buildings.

Every building gets a separate roof mesh named `<building_id>_ROOF`.
`roof_type` defaults to `flat`; `flat`, `gable`, and `hip` are supported.
Flat-roof `roof_height` is thickness (default `0.15` m); gable/hip
`roof_height` is rise above the walls (default `0.8` m). `roof_color` is
optional. Flat roofs support valid footprints including holes and
MultiPolygons. Gable and hip roof components must be convex and hole-free.
Gable roofs additionally require a usable two-part ridge division and ridge
ends aligned with footprint boundary cross-sections; some otherwise valid
irregular footprints will be rejected.

## Terrain

`terrain.elevation_points` contains `[x, y, z]` samples in local metres.
Coordinates/elevations must be finite numeric values; sample XY positions
must be unique and span a two-dimensional area. At least three samples are
required, and their convex hull must cover the land boundary. The triangulated
surface is clipped to the land polygon, including irregular land boundaries;
projected coverage, winding, face area, and boundary edge incidence are
validated.

Terrain is a surface mesh named `LAND_TERRAIN`. Elevation lookup uses a
spatial index. Plots, plot boundaries, roads, shared areas, buildings, floor
slabs, and roofs are draped by adding interpolated terrain elevation at their
existing vertices. Without terrain, the ordinary flat land base is generated.

Interpolation is piecewise linear over the sample triangulation. Existing
meshes are not remeshed at terrain breaklines, so sparse samples or coarse
meshes may not visibly follow every terrain detail. Terrain output is an
open surface rather than a solid land volume.

## Roads and shared areas

Road entries can use either:

- A polygon in `boundary` or `coordinates`; or
- A `centerline` coordinate sequence with positive `width`.

Road vertical thickness is `height` or legacy `width_height` (default
`0.08` m). `elevation` or `base_elevation` is an offset above the local
ground, defaulting to zero. Centerlines are buffered to road surfaces.
Roads at the same elevation are unioned at intersections; a connected
component uses the greatest input thickness. Different elevations remain
separate. Generated road mesh names include contributing road IDs, and
metadata retains those IDs.

Road-entry `color` fields are not consumed by current road mesh generation.
Road appearance uses the built-in asphalt colors or the top-level
`render_materials.road.color` override.

Shared areas are supplied in `parks`, `gardens`, `common_areas`,
`community_areas`, or `shared_areas`, or through the generic `areas` list.
They support Polygon/MultiPolygon GeoJSON geometry or boundary coordinates,
and are checked against the land boundary, plots, roads, and other shared
areas.

## Materials and textures

Supported `render_materials` categories are `land`, `plot`, `road`,
`building`, `roof`, `floor_slab`, `shared_area`, and `terrain`. A category
object accepts:

- `color`: RGB or RGBA channels in `[0, 255]` (RGB receives alpha 255);
- `roughness`: finite number in `[0, 1]`;
- `metallic`: finite number in `[0, 1]`.

Unknown categories/settings and invalid property values are rejected.
Defaults are deterministic and category-specific:

| Category | Roughness | Metallic |
|---|---:|---:|
| Land | 0.95 | 0.0 |
| Plot | 0.85 | 0.0 |
| Road | 0.92 | 0.0 |
| Building | 0.78 | 0.0 |
| Roof | 0.72 | 0.0 |
| Floor slab | 0.88 | 0.0 |
| Shared area | 0.90 | 0.0 |
| Terrain | 1.00 | 0.0 |

Without a texture, category colors override the category's per-object colors
and vertex colors remain in GLB `COLOR_0` attributes. A category may also
specify:

- `texture`: local PNG, JPEG, or WebP path. Relative paths resolve from the
  input layout JSON's directory; absolute paths are accepted. Images are
  validated and embedded in the GLB. The source path is not required by the
  GLB consumer.
- `uv_scale`: optional positive number or `[u, v]` pair, interpreted as
  texture repeats per metre. It is valid only when `texture` is present.

The optional texture decoder is installed with
`pip install -r requirements-textures.txt`; existing colour-only layouts do
not require Pillow. Texture application uses one continuous projection per
mesh to preserve vertex indexing and watertightness. Complex/irregular meshes
can show projection distortion. With a texture configured, its image is the
base appearance; optional category `color` is applied as a tint, otherwise
the texture is untinted. Omitting `texture` preserves the previous colour-only
fallback. The GLB PBR material retains roughness, metallic and embedded
base-colour texture data.

```json
{
  "render_materials": {
    "building": {
      "texture": "textures/facade.png",
      "uv_scale": [0.5, 0.5],
      "roughness": 0.82,
      "metallic": 0.0
    }
  }
}
```

## Interactive viewer, selection, and Blender

`src/camera_utils.py` exposes `inspection_camera_views(bounds, margin=1.15,
aspect_ratio=4/3)` and `get_scene_inspection_views(scene)`. They return
orthographic top, isometric, and side poses fitted to scene bounds.
`src/blender_inspect.py` imports a GLB, frames imported mesh bounds, renders
three PNG images, and saves an editable `.blend` project with the isometric
camera active. GLBs do not claim portable embedded default cameras; the
interactive camera controls are provided by the standalone web viewer.

Run the viewer with a local static server from `graphics-3d`:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/viewer/`, choose or drop a self-contained `.glb`,
or open a same-origin GLB directly with
`http://localhost:8000/viewer/?model=../output/layout.glb`. The viewer uses
Three.js modules pinned to version 0.180.0 from jsDelivr and needs internet
access to load those modules. It supports perspective and orthographic
projection, zoom, rotate, pan, reset, and top/front/side/isometric views.
Keyboard shortcuts are `T`, `F`, `S`, `I`, `P`, `R`, and `Esc`.

Plots, buildings, roads, and shared areas are selectable by click or object
list. Selection highlights only the loaded viewer copy and clearing restores
the original materials. GLB `landgenInspection` extras carry available
plot/building/road/shared-area metadata. The viewer reports fields actually
present, calculates loaded-mesh bounds, and derives plot-associated building
IDs from building `plot_id`; absent source metadata is shown as unavailable
rather than inferred. Roofs and floor slabs are not separate building
selection records. Use the browser integration harness at
`viewer/tests.html?model=../output/layout.glb`; it runs camera, zoom,
projection, selection, metadata, reload, and error checks. An optional
`alternate` query parameter can load a second GLB during the same run.

Blender 5.3.0 rendering was run and visually checked for the advanced
building-validation layout. The GLB contains flat, gable, and hip roofs,
2-/3-floor buildings, and their slabs. The saved `.blend` was reopened and
checked for its mesh objects and three inspection cameras. The side view is a
single orthographic projection and can occlude buildings aligned behind one
another.

Generated visual-validation outputs are under
`output/phase3_advanced_visual_validation/`:

- `advanced_building_validation.json`
- `advanced_building_validation.glb`
- `renders/landgen_top.png`
- `renders/landgen_isometric.png`
- `renders/landgen_side.png`
- `renders/landgen_inspection.blend`

## Geometry cleanup and GLB export

`optimize_mesh()` merges exactly coincident vertices (including vertex color
in its merge key), removes duplicate and zero-area faces, and removes
unreferenced vertices. It does not simplify geometry, move vertices, or merge
separately named scene objects. Watertight input meshes are checked to remain
watertight.

`export_layout()` copies the scene, applies the established Z-up to glTF
Y-up rotation, adds category PBR materials, reloads the staged GLB with
Trimesh, and checks object names/count and per-object placement/bounds before
publishing it at the requested path. A failed export is surfaced with its
destination path and does not replace an existing destination with a partial
file. GLB verification covers vertex colors and PBR materials as well as
terrain, roads, shared areas, buildings, slabs, and roofs. Optional textures
are embedded with their UVs in the GLB binary.

## JSON input contract as implemented

All layout coordinates use local metres in `[x, y]`; elevations use Z in
metres. A multi-plot layout requires `plots` as a list, `coordinate_system`
equal to `"local_meters"`, and `units` equal to `"meters"`. `layout_id` is
optional. Land geometry is accepted as `land_boundary` or fallback `boundary`.
If land geometry is absent, land-boundary-dependent features (including
terrain and buildings) cannot be used.

```json
{
  "layout_id": "LAYOUT_EXAMPLE",
  "coordinate_system": "local_meters",
  "units": "meters",
  "land_boundary": [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]],
  "plots": [
    {
      "plot_id": "PLOT_001",
      "boundary": [[1, 1], [9, 1], [9, 9], [1, 9], [1, 1]],
      "height": 0.5,
      "color": [65, 150, 75, 255]
    }
  ],
  "roads": [
    {
      "road_id": "ROAD_001",
      "centerline": [[10, 1], [10, 19]],
      "width": 2.0,
      "height": 0.08,
      "elevation": 0.0
    }
  ],
  "buildings": [
    {
      "building_id": "BUILDING_001",
      "plot_id": "PLOT_001",
      "boundary": [[2, 2], [6, 2], [6, 6], [2, 6], [2, 2]],
      "floor_count": 3,
      "floor_height": 2.8,
      "height": 8.4,
      "base_elevation": 0.5,
      "color": [175, 85, 65, 255],
      "roof_type": "gable",
      "roof_height": 1.2,
      "roof_color": [145, 75, 55, 255]
    }
  ],
  "terrain": {
    "elevation_points": [
      [0, 0, 0], [20, 0, 1], [20, 20, 2], [0, 20, 1], [10, 10, 1.5]
    ]
  },
  "render_materials": {
    "road": {"color": [48, 52, 58, 255], "roughness": 0.92, "metallic": 0.0}
  }
}
```

The following details are important for producers:

- Plots accept `plot_id` or `id`, and `boundary` or `coordinates`.
  Plot `height` defaults to `0.5` m and plot color has a graphics default.
- Buildings require `building_id`, `plot_id`, a footprint, and either legacy
  `height` or enough floor fields to determine the total height. Footprints
  accept `boundary`, `polygon`, or GeoJSON Polygon/MultiPolygon in `geometry`.
  `floor_count` must be a positive finite integer; `floor_height` and total
  `height` must be positive finite values. If total height is supplied with
  floor fields, it must equal `floor_count * floor_height`. If one floor
  dimension is omitted, it is inferred from total height only when possible.
  `base_elevation` defaults to assigned plot height and may not be lower.
- Roof fields are `roof_type`, `roof_height`, and `roof_color`; roof type
  defaults to flat.
- For polygon roads, entries accept `boundary` or `coordinates`. A centerline
  entry needs `width`. The legacy/backend top-level singular `road` object
  accepts GeoJSON Polygon/MultiPolygon in `road.geometry`. Do not assume
  `geometry` on entries inside the `roads` list is parsed as GeoJSON.
- Shared-area collection entries accept `boundary`/`coordinates` or GeoJSON
  Polygon/MultiPolygon `geometry`; IDs use `area_id` or `id`. Generic `areas`
  use `area_type`, `type`, or `category` aliases for park/garden/common/
  community/shared/facility categories.
- Buildable/setback input is optional: top-level `buildable_geometry` and
  `setbacks.geometry` / `setbacks.full_setback_zone_geometry` accept GeoJSON
  Polygon/MultiPolygon.
- Optional rendering-only `render_materials` must not be treated as a
  replacement for geometry, placement, or elevation fields.

For regular existing Phase 2 layout JSON, terrain and building fields remain
optional. Layouts without terrain continue to generate the flat land base.
Legacy height-only building records remain accepted and retain their original
single-extrusion wall path; roofs now default to a separate flat roof mesh.
Existing sample JSON files require no migration. The single-land
`src/main.py` CLI consumes a different land-only format (`land_id`, `name`,
and `boundary`); multi-plot generation is provided by
`src.plot_generator.generate_layout(input_file, output_file)`.

## Current backend-to-graphics integration status (2026-12-25)

### Backend JSON contract verified

The actual automatic-planning path in `backend/app/main.py` calls
`generate_intelligent_layouts()` and serializes the selected document through
`export_land_layout_json()`. The generated graphics document uses
`coordinate_system: "local_meters"`, `units: "meters"`, X/Y coordinate order,
a closed land boundary, plots with IDs and boundaries, a singular legacy
`road` GeoJSON object, and `common_areas` records with `common_area_id`.
Geographic request coordinates are converted to local metres by the backend;
the graphics parser consumes the resulting metre coordinates without another
projection or axis conversion.

The actual JSON used for this check is
`output/vinyasa_final_integration_20261225/backend_samples/vinyasa-backend-auto-20261225.json`.
It parsed as **56 plots, 1 road, 1 shared area, 0 buildings, and no terrain**.
The land is approximately 60.11 x 39.81 metres. The backend's shared-area ID
`PARK_001` exposed a graphics parser gap: `parse_shared_areas()` previously
ignored `common_area_id`. The parser now accepts that existing backend field
as an ID alias, and a focused regression test covers it. No backend JSON
contract was changed.

### Actual graphics generation and viewer check

The actual JSON was passed to the production multi-plot entry point
`src.plot_generator.generate_layout(input_file, output_file)`. The resulting
GLB is
`output/vinyasa_final_integration_20261225/phase3_glb/actual_backend_automatic_layout_idfix.glb`.
It reloaded through Trimesh with **117 scene meshes**, including all 56 plots,
`ROAD_NETWORK_ROAD_BACKEND_1`, and the preserved `PARK_001` mesh. A separate
new file was used; the earlier integration GLB and existing validation
artifacts were not overwritten.

The browser harness passed **24 checks** against this GLB, including camera
presets, projection switching, rotation, pan, zoom/reset, plot selection and
restoration, road/shared-area identification, replacing the loaded GLB with a
different valid GLB, and reporting an expected missing-file error without
crashing. The viewer listed 58 selectable objects and displayed `PARK_001`.
At a 375-pixel viewport, the page and viewer had no horizontal overflow.
Building-selection checks do not apply to this backend output because it
contains no buildings.

Blender 5.3.0 imported the generated GLB and rendered top, isometric, and side
views. The top and isometric images were inspected; the side view is nearly
edge-on as expected for this flat layout with no buildings or terrain. The
saved `.blend` reopened successfully with **121 objects, 117 meshes, and 3
cameras**.

### Remaining integration gap and constraints

`backend/app/graphics_integration.py` now dispatches valid nonempty plot lists
to `graphics-3d/src/phase3_cli.py`, which calls
`src.plot_generator.generate_layout()`. Boundary-only inputs and older
global-`building_height` layouts without explicit building records still use
the legacy `graphics-3d/src/main.py` path, preserving its building-mass
behavior. A backend API test exercises automatic planning through the Phase 3
CLI and reloads the generated GLB; boundary-only and global-height tests
verify legacy dispatch.

The exercised layout contains no building or terrain data, so it does not
validate backend generation of buildings, floors, roofs, or terrain. The
registry entries in `backend/planning_rules/registry.json` are all
`unverified_pending_source`, have no government source, and apply no mandatory
rules. The ML evaluation metrics are explicitly measured against a synthetic
geometry objective, not real-world preference or legal compliance.

No `.env` is present and Flutter/Dart are unavailable on PATH. Consequently,
live Supabase/database/RLS/storage checks and Flutter build/runtime checks
were not performed. No live database writes were attempted.

## Verification record

- Backend: `python -B -m pytest -q tests` from `backend` — **241 passed**,
  with one Starlette/httpx deprecation warning.
- ML: `python -B -m pytest -q ml/tests` from the repository root —
  **12 passed**.
- Graphics: `python -B -m pytest -q tests` from `graphics-3d` —
  **144 passed**.
- Python syntax check: AST parsing passed for **49** backend, ML, and
  graphics source/test files.
- Browser viewer integration page — **24 checks passed**, including loading
  the Phase 3 GLB, switching to the legacy GLB, interactions, selection, and
  missing-file handling.
- Focused backend dispatch/legacy route checks — **2 passed**.
- Flutter/Dart formatting, analysis, and tests were not run because the SDK
  is unavailable; live Supabase checks were not run because credentials and
  authorization are unavailable.
- The backend route test verifies JSON response metadata, Phase 3 dispatch,
  plot/road/park scene names, GLB reload, and the downloadable GLB response.
  Invalid layouts are rejected without creating artifacts.
- Unstaged `git diff --check` passed. The staged merge diff's check still
  reports trailing whitespace in eight incoming PDF, log, and CSV files; those
  incoming files were left untouched.
- The actual backend JSON-to-GLB reload verified object names and geometry
  bounds. The legacy backend-generated GLB was also used as the alternate
  valid GLB in the browser reload test.
- Existing Phase 3 tests and prior validation continue to cover buildings,
  floor slabs, roofs, terrain, PBR materials, textures, and GLB export. Those
  features were not all present in this backend-generated sample.

## Viewer and texture limitations

- The web viewer loads Three.js 0.180.0 modules from jsDelivr and needs network
  access plus WebGL. It loads self-contained `.glb` files; `.gltf` files with
  external dependencies are not supported.
- Texture support embeds one base-colour image per configured material
  category (PNG, JPEG, or WebP). Normal/roughness/metallic image maps and
  texture atlases are not part of this feature.
- UVs use one continuous planar projection per mesh to preserve vertex
  sharing/watertightness. Complex geometry can show projection distortion.
- GLBs that predate `landgenInspection` are supported by mapping available
  Trimesh extras and calculating plot area from geometry. Values not present
  in older GLBs (for example a legacy floor height) remain unavailable.

## Integration requirements and team clarifications

### Backend team

1. Production wiring from automatic-planning responses to the Phase 3
   multi-plot generator is implemented and verified by the backend route test.
   Valid nonempty plot layouts use the Phase 3 CLI adapter; boundary-only and
   older global-`building_height` inputs retain the legacy path.
2. Document the projection/origin used for geographic requests and preserve
   the serialized `local_meters` X/Y coordinates. Do not send raw EPSG:4326
   coordinates to the graphics parser or apply a second projection.
3. Keep the current entry-point split: `src/main.py` is the single-land CLI;
   multi-plot layouts use `src/phase3_cli.py`, which calls
   `src.plot_generator.generate_layout()`.
4. Confirm the producer's exact land and road shape. The graphics loader
   accepts `land_boundary`/`boundary`, and its legacy top-level `road.geometry`
   GeoJSON path is distinct from the `roads` list's `boundary`/`coordinates`/
   `centerline` inputs.
5. Keep plot IDs stable and ensure each building `plot_id` resolves to exactly
   one plot. Pass local-metre X/Y coordinates; do not send lon/lat or apply a
   second axis conversion.
6. If emitting buildings, ensure their footprints obey plot/land/buildable/
   setback containment and do not overlap roads, shared areas, or other
   buildings. Confirm whether optional buildable/setback geometries are
   consistently present.
7. Agree on elevation meaning: plot height is an extrusion above Z=0;
   building base defaults to assigned plot height; road elevation is a
   ground-relative offset and is added to terrain when terrain is present.
8. Road record colors are currently ignored; use the graphics-only
   `render_materials.road.color` if a category-wide road color is required.

### ML team

1. Confirm whether the ML/layout producer will emit `floor_count`,
   `floor_height`, and/or total `height`, and keep supplied values consistent.
2. For pitched roofs, emit convex, hole-free building footprints. Confirm
   whether the model should choose roof type/height or leave the flat-roof
   default; some valid irregular polygons are not supported for pitched roofs.
3. Confirm terrain sample density and elevation semantics. Samples must span
   two dimensions and their convex hull must cover the complete land
   boundary; no extrapolation outside sampled coverage is performed.
4. Keep IDs and local-metre coordinate order stable across optimization and
   graphics outputs so scene names and spatial placements remain traceable.

## Current worktree note

At the latest read-only status check, the branch remained `vamshi` at
`c4488eb`, with `MERGE_HEAD` at `f7690e6` and no unmerged index entries.
There were 277 staged paths, 14 unstaged paths, and 23 untracked paths; all
were preserved. The untracked `src/phase3_cli.py` is referenced by backend
dispatch; it must be included in the eventual merge result or the dispatched
route will fail after merge finalization. The staged merge diff still has
whitespace warnings in eight incoming PDF, log, and CSV files, which were left
untouched. Integration artifacts remain in the dated output directory above.
No commit, push, merge finalization, or branch switch was performed.
