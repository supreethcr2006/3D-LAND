# LANDGEN 3D Graphics Module

The graphics module reads validated local-metre land boundaries and optional
layout data, builds 3D land and layout meshes, and exports GLB models. It
supports single-land generation, multi-plot visualization, standalone use, and
backend integration.

It uses Python, Shapely and Trimesh to process polygon geometry, generate 3D
meshes, visualize plot boundaries, create connected road networks, and export
models in GLB format.

## 2. Features

- JSON land-data loading and validation.
- Coordinate handling using local metres.
- 3D land and plot extrusion.
- Multiple plot generation.
- Regular and irregular plot geometry support.
- Plot boundary visualization.
- Connected road network generation.
- Separate park, garden, and common-area meshes.
- Different plot and road surface colours.
- GLB model export.
- Mesh naming and coordinate preservation.
- Automated geometry and export testing.

## 3. Technologies Used

- Python
- Shapely – polygon geometry processing.
- Trimesh – 3D mesh creation and GLB export.
- Pytest – automated testing.

## 4. Installation

Open a terminal in the `graphics-3d` directory.

Install dependencies:

```powershell
pip install -r requirements.txt
```

## 5. Input JSON Format

The module uses JSON input files.

For single-land generation, the input contains:

- `land_id`
- `coordinate_system` set to `local_meters`
- `units` set to `meters`
- `boundary` containing polygon coordinates.

For multiple plot layouts, the input contains:

- `layout_id`
- `coordinate_system` set to `local_meters`
- `units` set to `meters`
- Optional `terrain` object containing `elevation_points` as `[x, y, z]`
  samples in local metres. At least three unique, non-collinear points are
  required, and their convex hull must cover the land boundary. The samples
  form a triangulated terrain surface clipped to the land polygon, including
  irregular boundaries. Without `terrain`, the existing flat land base is
  generated unchanged.
- `plots` containing plot IDs, polygon boundaries, heights and colours.
- `roads` containing road IDs, polygon boundaries, heights and colours.
  Existing `boundary`/`geometry` road polygons retain their provided widths.
  A road may alternatively provide a `centerline` coordinate sequence and
  positive `width`; the graphics module buffers it into a surface. `height`
  (or legacy `width_height`) controls vertical road thickness, and optional
  `elevation` (or `base_elevation`) sets its base offset in metres. Roads at
  the same elevation are unioned at intersections into connected watertight
  surfaces; where connected inputs have different thicknesses, the network
  uses the greatest thickness. Roads at different elevations remain separate.
- Optional `parks`, `gardens`, `common_areas`, `community_areas`, or
  `shared_areas` arrays. Each entry accepts a `boundary` coordinate ring or a
  GeoJSON `Polygon`/`MultiPolygon` in `geometry`; `area_id` and `color` are
  optional. Generic `areas` entries can use `area_type` values such as
  `park`, `garden`, `common_area`, `community_area`, or `shared_area`.
- Optional `buildings` array. Every entry requires `building_id`, `plot_id`,
  and a polygon footprint provided as `boundary` or GeoJSON `geometry`.
  Existing single-extrusion entries specify `height`. Multi-floor entries can
  specify `floor_count` and `floor_height`; total `height` is optional and
  defaults to their product. If supplied, it must equal that product. When one
  floor dimension is omitted, it can be inferred from `height` if the resulting
  floor count is a positive integer. `color` and `base_elevation` are optional;
  the base elevation defaults to the assigned plot's height (the top surface).
  An explicit base elevation below the assigned plot height is rejected.
  Floor-configured buildings have visible facade divisions and a separate,
  named horizontal slab mesh at each internal floor elevation. Slabs are
  slightly inset from the footprint edge to avoid intersecting the exterior
  wall surfaces; a building with `floor_count` floors has `floor_count - 1`
  internal slab meshes. `roof_type` accepts `flat`, `gable`, or `hip` and
  defaults to `flat`; `roof_height` and `roof_color` are optional. For flat
  roofs, `roof_height` is the roof thickness (default `0.15` m); for gable and
  hip roofs it is the rise above the walls (default `0.8` m). Roof meshes are
  named `<building_id>_ROOF`. Flat roofs support all valid building footprints;
  hip roofs require convex footprints without holes. Gable roofs also require
  each ridge end to align with a boundary cross-section.

Terrain example:

```json
{
  "terrain": {
    "elevation_points": [
      [0, 0, 1.0],
      [10, 0, 1.5],
      [10, 10, 2.1],
      [0, 10, 1.2],
      [5, 5, 2.4]
    ]
  }
}
```

Terrain elevations are added to existing Z offsets at mesh vertices, so plots,
roads, shared areas, buildings, floors and roofs follow the terrain while
retaining their configured heights and relative elevations. Terrain is
exported as `LAND_TERRAIN` in GLB; the existing Z-up scene and Y-up export
convention is unchanged.

Terrain samples must have finite numeric coordinates/elevations and unique
`[x, y]` positions. The triangulated surface is checked for full projected
coverage and manifold edge incidence along the land boundary. A spatial index
accelerates elevation lookup for draped scene vertices. Interpolation is
piecewise linear between samples; scene meshes are draped at their existing
vertices rather than remeshed at terrain breaklines, so sparse samples or
coarse object meshes may not show every terrain detail.

### PBR materials

The graphics module assigns deterministic GLB PBR materials to land, plots,
roads, buildings, roofs, floor slabs, shared areas and terrain. Defaults use
category-appropriate roughness and non-metallic surfaces. Existing per-object
colours remain the default vertex colours and are preserved in GLB
`COLOR_0` attributes.

An optional top-level `render_materials` object customizes a category's
`color` (RGB or RGBA channels from 0 to 255), `roughness` (0 to 1), and
`metallic` (0 to 1). The available categories are `land`, `plot`, `road`,
`building`, `roof`, `floor_slab`, `shared_area`, and `terrain`. A category
colour overrides existing per-object colours for that category; omitted
properties retain deterministic defaults.

```json
{
  "render_materials": {
    "road": {
      "color": [48, 52, 58, 255],
      "roughness": 0.92,
      "metallic": 0.0
    },
    "roof": {
      "color": [125, 75, 55, 255],
      "roughness": 0.7,
      "metallic": 0.05
    }
  }
}
```

Optional local image textures can be configured per material category. Pillow
is only required when a texture is used; existing colour-only layouts do not
need it. Texture UVs, PBR properties, and embedded image data are retained in
GLB exports. See [Image textures](#image-textures) for the exact fields and
path rules.

Road centerline example:

```json
{
  "road_id": "ROAD_CENTERLINE",
  "centerline": [[1, 5], [6, 5], [9, 8]],
  "width": 2.5,
  "height": 0.12,
  "elevation": 0.0
}
```

`elevation` is an offset above the local ground surface. When terrain is
present, terrain elevation is added to that offset at road mesh vertices.

Example building entries:

```json
[
  {
    "building_id": "BUILDING_FLAT",
    "plot_id": "PLOT_001",
    "boundary": [[1, 1], [4, 1], [4, 4], [1, 4], [1, 1]],
    "height": 6
  },
  {
    "building_id": "BUILDING_GABLE",
    "plot_id": "PLOT_001",
    "boundary": [[5, 1], [9, 1], [9, 4], [5, 4], [5, 1]],
    "height": 6,
    "roof_type": "gable",
    "roof_height": 1.2,
    "roof_color": [145, 75, 55, 255]
  },
  {
    "building_id": "BUILDING_HIP",
    "plot_id": "PLOT_001",
    "boundary": [[1, 5], [5, 5], [5, 9], [1, 9], [1, 5]],
    "height": 6,
    "roof_type": "hip"
  }
]
```

All supplied polygons must already be valid. The loader rejects invalid land,
plot, road, setback, building, and shared-area geometry instead of silently
repairing it. Valid `MultiPolygon` shared areas retain all of their components.

All coordinates use the local-metre coordinate system.

### Sample JSON files

- `samples/multi_plot_layout.json` – regular layout with four plots.
- `samples/irregular_multi_plot_layout.json` – layout containing irregular plot geometry.
- `samples/large_multi_plot_layout.json` – larger layout containing nine plots and four roads.
- `samples/park_common_area_layout.json` – plots, a road, an irregular park and a common area.
- `samples/building_layout.json` – two plots and buildings with different heights and footprint formats.

## 6. Single Land Generation

Run the existing single-land workflow:

```powershell
python .\src\main.py --input-json rectangular_land.json --output-glb .\output\rectangular_land_model.glb
```

A relative input filename is resolved under `samples`; the output path is
resolved from the current working directory. With no arguments, the CLI uses
`samples/backend_land.json` and writes the model to `output`. Generated meshes
retain the source local-metre coordinate origin.

The rotated backend layout can be validated separately:

```powershell
python -c "from src.plot_generator import generate_layout; generate_layout('samples/backend_land.json', 'output/backend_rotated_boundary_fixed_validation.glb')"
```

## 7. Multiple Plot Generation

The multiple plot generation workflow is implemented in `src/plot_generator.py`.

### Regular layout

```powershell
python -c "from src.plot_generator import generate_layout; generate_layout('samples/multi_plot_layout.json', 'output/multi_plot_layout.glb')"
```

### Irregular layout

```powershell
python -c "from src.plot_generator import generate_layout; generate_layout('samples/irregular_multi_plot_layout.json', 'output/irregular_multi_plot_layout.glb')"
```

### Large layout

```powershell
python -c "from src.plot_generator import generate_layout; generate_layout('samples/large_multi_plot_layout.json', 'output/large_multi_plot_layout.glb')"
```

The workflow generates individual plot meshes, plot boundaries, connected road
network meshes, and distinct meshes for shared spaces. Shared areas must be
valid polygons contained by the land boundary when supplied, and may not
overlap plots, roads, or other shared areas.

Each optional building is extruded as a separate mesh using its footprint and
height. Its footprint must be inside the referenced plot and land boundary and
must not overlap other plots, roads, shared areas, or other buildings. An
intentional footprint overlap with its assigned plot is allowed. Building
footprints must also be contained in the intersection of their assigned plot
and `buildable_geometry` when that optional geometry is supplied.
`setbacks.geometry` and `setbacks.full_setback_zone_geometry` are treated as
prohibited regions; positive-area intersections are rejected, while boundary
contact alone is allowed. These checks support Polygon and MultiPolygon
buildable/setback geometries. If buildable or setback geometry is absent, it
does not add a placement restriction. Building meshes use `building_id` as
their scene name and are included in GLB exports.

## 8. 3D Visualization and Materials

The module uses different colours to distinguish plot surfaces, bottom faces, side faces, boundaries and roads.

- Plot surfaces use their configured colours.
- Plot boundaries are generated as separate 3D meshes.
- Road surfaces use an asphalt-grey appearance.
- Road edges use a darker appearance.

These features improve plot separation and overall 3D visualization.

### Geometry cleanup

Generated scene meshes receive a conservative cleanup before export. It merges
only exactly coincident vertices (retaining distinct per-vertex color seams),
removes duplicate or zero-area faces, and drops vertices left unused by those
removals. Watertight meshes are checked to remain watertight.

The pipeline does not simplify or decimate meshes, move vertices, or combine
separately named scene objects. Land and plot boundaries, object names and IDs,
face colours, building floors/slabs/roofs, roads, shared areas, and terrain
therefore retain their generated geometry. Cleanup also avoids filtering small
but nonzero-area faces, so narrow details are not discarded by a size threshold.

## 9. GLB Export

Generated 3D models are exported in GLB format.

GLB export stages the file beside its destination, applies the existing Y-up
conversion and category PBR materials, then reloads it with Trimesh to verify
that scene object names/count and per-object placement and bounds were
preserved. Vertex normals are explicitly embedded for the exported PBR
geometry. The finished file replaces the destination only after these checks
pass; failures include the destination path and leave no partial export.
Vertex colours remain embedded alongside PBR materials and optional embedded
image textures.

The export workflow is tested for:

- 3D geometry.
- Object names/count and per-object dimensions and placement.
- Plot coordinate preservation and the existing Y-up conversion.
- Vertex colours and PBR materials after GLB reload.
- Buildings, floor slabs, roofs, roads, terrain and shared areas.
- Large layouts, successful output-path creation, and clear failure handling.

The standalone interactive viewer included with this module can load any
self-contained GLB, inspect selectable layout objects, and interactively frame
the scene. It uses Three.js ES modules from jsDelivr and therefore needs an
internet connection to load the viewer libraries.

From the `graphics-3d` directory, start a local static server:

```powershell
python -m http.server 8000
```

Open `http://localhost:8000/viewer/`, then choose or drop a `.glb` file. A
same-origin model can also be opened directly, for example
`http://localhost:8000/viewer/?model=../output/layout.glb`. The viewer accepts
GLB files with embedded resources; standalone `.gltf` files that depend on
external assets are not supported.

Mouse and keyboard controls:

| Action | Control |
|---|---|
| Rotate | Left-drag |
| Pan | Right-drag |
| Zoom | Mouse wheel, `+` / `−` buttons |
| Reset | Reset view button or `R` |
| Top / front / side / isometric | View buttons or `T` / `F` / `S` / `I` |
| Perspective / orthographic | Projection button or `P` |
| Clear selection | Clear selection button or `Esc` |

Select a plot, building, road, or shared area by clicking it in the viewport
or using the object list. Selection highlights only the loaded viewer copy;
the GLB data is not changed. The inspector displays metadata present in GLB
extras. It calculates bounding dimensions from the loaded mesh, but does not
invent missing IDs, floor values, elevations, or areas. Plot association lists
are derived from building `plot_id` metadata. Building roof/slab components
are not separate selectable building records.

The browser integration test harness exercises loading, camera presets, zoom,
left-drag rotation, right-drag panning, reset, projection switching, object
selection, and displayed metadata. Serve the module as above, then open
`http://localhost:8000/viewer/tests.html?model=../output/layout.glb`.
The harness reports which checks passed for the supplied GLB; tests for roads,
shared areas, and multi-floor metadata run when those objects exist in it.

### Image textures

Install the optional image decoder only when using textures:

```powershell
pip install -r requirements-textures.txt
```

Set `texture` under a supported category in `render_materials`. Paths are
resolved relative to the input layout JSON file; absolute paths are also
accepted. The image is validated and embedded into the GLB, so viewers do not
need access to the original texture file. Supported formats are PNG, JPEG, and
WebP. Missing files, invalid images, and unsupported formats are rejected.
`uv_scale` is optional and accepts a positive number or `[u, v]` pair of
positive numbers, interpreted as texture repeats per metre. The mapping is a
continuous projection per mesh, which avoids splitting mesh vertices and
preserves watertight topology; complex shapes may show projection distortion.

When a texture is configured, its image supplies the surface appearance.
Optional category `color` acts as a tint; without it, the texture is untinted.
When no texture is configured, the existing vertex-colour and PBR fallback is
unchanged. The export path retains the image, UV coordinates, texture sampler,
PBR roughness/metallic values, and `COLOR_0` data.

Example (paths relative to the JSON file):

```json
{
  "render_materials": {
    "building": {
      "texture": "textures/facade.png",
      "uv_scale": [0.5, 0.5],
      "roughness": 0.82,
      "metallic": 0.0
    },
    "road": {
      "texture": "textures/asphalt.jpg",
      "uv_scale": 1.0,
      "color": [230, 230, 230, 255]
    }
  }
}
```

### Camera and Blender inspection

The generated scene remains in the existing Z-up local-metre coordinates and
GLB export continues to convert geometry to glTF's Y-up convention. Because
viewer handling of embedded GLB cameras is inconsistent, exports do not claim
to set a portable default camera. Use the included Blender inspection script
to import an exported GLB, frame all imported mesh bounds, and render
orthographic top, isometric, and side views:

```powershell
blender --background --python .\src\blender_inspect.py -- `
  .\output\layout.glb `
  --output-dir .\output\layout_inspection
```

The workflow writes `landgen_top.png`, `landgen_isometric.png`,
`landgen_side.png`, and `landgen_inspection.blend` to the chosen directory.
The saved Blender project opens with the isometric camera active; select one
of the `LANDGEN_CAMERA_*` cameras to inspect another view. This remains a
separate offline render workflow; the web viewer provides the interactive
controls.
The standard-library `get_scene_inspection_views(scene)` helper provides
orthographic camera poses framed from the complete scene bounds for use by
other renderers.

Generated files are saved in the `output/` directory.

Example:

```text
output/
    multi_plot_layout.glb
    irregular_multi_plot_layout.glb
    large_multi_plot_layout.glb
```

## 10. Backend Integration

The backend starts `src/main.py` as a subprocess using the backend's Python
interpreter and explicit JSON/GLB paths. It writes the input JSON to
`samples/<land_id>.json`, then publishes the exported model as
`output/<land_id>_model.glb`.

The API exposes model downloads at:

```text
/api/v1/lands/{land_id}/model
```

See [the backend README](../backend/README.md) for setup and endpoint details.

Single-land generation uses a 0.5 metre base thickness. Optional backend
layouts render the supplied plots, road, common areas, setbacks, and building
height; subdivision remains the backend's responsibility. The multi-plot
workflow uses the component heights specified in its JSON input.

The `backend_land.json` sample preserves the backend's precise `boundary` and
uses `land_boundary` for the separate 12 × 12 m multi-plot fixture. The graphics
layout loader uses `land_boundary` when present; backend requests without that
field use `boundary`.

### Coordinate and boundary conventions

- Source coordinates use the `local_meters` X/Y plane. Z is elevation in metres.
- In `src/plot_generator.py`, plot meshes are extruded from Z=0 to their
  configured heights. Their boundary outlines are 0.04 m wide and 0.03 m high,
  beginning at the plot top surface.
- In the backend-integrated `src/main.py` layout workflow, plot surfaces sit on
  the land base, with flat 0.15 m wide boundary overlays raised 0.0005 m above
  those surfaces. An optional `building_height` extrudes each plot into a
  building mass.
- Land, plot, road, park, and building coordinates are preserved in the source
  X/Y origin. The single-land workflow no longer translates the polygon centroid.
- Layout export rotates the complete scene from Z-up to the GLB Y-up convention.

## 11. Automated Testing

Run the multi-plot test suite from the `graphics-3d` directory:

```powershell
python -m pytest tests/test_plot_generator.py -v
```

Run the complete graphics suite:

```powershell
python -m pytest tests/ -v
python -m compileall -q src tests
```

The test suite covers:

1. Loading multiple plots and roads.
2. Plot areas and extrusion heights.
3. 3D object generation.
4. Connected road network generation.
5. GLB export.
6. Irregular plot area and height.
7. Irregular plot mesh geometry.
8. GLB coordinate preservation.
9. GLB face-colour preservation.
10. Intersecting roads with different colours.
11. Large layout generation.
12. Large layout GLB export.
13. Building footprints, heights, containment and overlap validation.
14. Building names, coordinates, colors and GLB export/reload.
15. Shared-area geometry parsing, export, MultiPolygon handling and overlap validation.

## 12. Output

The module generates 3D land models in GLB format.

These models support 3D visualization and further frontend integration.
