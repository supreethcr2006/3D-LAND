# LANDGEN 3D Graphics — Phase 3 Integration Handoff

## Status

Phase 3 graphics implementation is ready for integration review. The handoff
describes the implementation currently in `src/plot_generator.py`, the camera
utilities, README, samples, tests, and the advanced Blender validation output.
It does not change the backend or ML JSON contract.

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
  `render_materials` overrides. Image textures are not implemented.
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

Category colors override the category's per-object colors. Vertex colors
remain in GLB `COLOR_0` attributes alongside PBR materials. Image textures,
UV generation, and image embedding are unsupported.

## Camera inspection and Blender

`src/camera_utils.py` exposes `inspection_camera_views(bounds, margin=1.15,
aspect_ratio=4/3)` and `get_scene_inspection_views(scene)`. They return
orthographic top, isometric, and side poses fitted to scene bounds.
`src/blender_inspect.py` imports a GLB, frames imported mesh bounds, renders
three PNG images, and saves an editable `.blend` project with the isometric
camera active. GLBs do not claim portable embedded default cameras or
interactive camera controls.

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
terrain, roads, shared areas, buildings, slabs, and roofs.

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

## Verification record

- Complete graphics suite: **126 passed**.
- Python compilation: `python -m compileall -q src tests` passed.
- `git diff --check` passed.
- Representative rectangular, irregular, large, shared-area, backend,
  terrain, roads, multi-floor buildings, slabs, and roofs were exported and
  reloaded with Trimesh; names/counts, transformed bounds, colors, and PBR
  categories were checked.
- Advanced building GLB: 16 scene meshes; roof/slab names and dimensions,
  plot placement, non-overlap, finite/nondegenerate geometry, and roof/slab
  vertex colors were checked.
- Blender 5.3.0 generated top, isometric, and side renders at 1280x960 and
  saved the editable project. The render images were inspected and the
  `.blend` reopened successfully.

## Integration requirements and team clarifications

### Backend team

1. Confirm which graphics entry point the integration invokes. `src/main.py`
   is the single-land CLI; multi-plot layouts use
   `src.plot_generator.generate_layout()`. Agree whether a wrapper/CLI is
   needed rather than relying on a Python `-c` invocation.
2. Confirm the producer's exact land and road shape. The graphics loader
   accepts `land_boundary`/`boundary`, and its legacy top-level `road.geometry`
   GeoJSON path is distinct from the `roads` list's `boundary`/`coordinates`/
   `centerline` inputs.
3. Keep plot IDs stable and ensure each building `plot_id` resolves to exactly
   one plot. Pass local-metre X/Y coordinates; do not send lon/lat or apply a
   second axis conversion.
4. If emitting buildings, ensure their footprints obey plot/land/buildable/
   setback containment and do not overlap roads, shared areas, or other
   buildings. Confirm whether optional buildable/setback geometries are
   consistently present.
5. Agree on elevation meaning: plot height is an extrusion above Z=0;
   building base defaults to assigned plot height; road elevation is a
   ground-relative offset and is added to terrain when terrain is present.
6. Road record colors are currently ignored; use the graphics-only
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

At handoff creation, branch `vamshi` had pre-existing modifications in
`README.md`, `src/plot_generator.py`, and `tests/test_plot_generator.py`,
alongside untracked recovery/generated files. These are existing work and
must remain preserved; this report does not include them as changes. No
commit, push, merge, or branch switch was performed.
