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
- `plots` containing plot IDs, polygon boundaries, heights and colours.
- `roads` containing road IDs, polygon boundaries, heights and colours.
- Optional `parks`, `gardens`, `common_areas`, `community_areas`, or
  `shared_areas` arrays. Each entry accepts a `boundary` coordinate ring or a
  GeoJSON `Polygon`/`MultiPolygon` in `geometry`; `area_id` and `color` are
  optional. Generic `areas` entries can use `area_type` values such as
  `park`, `garden`, `common_area`, `community_area`, or `shared_area`.
- Optional `buildings` array. Every entry requires `building_id`, `plot_id`,
  `height`, and a polygon footprint provided as `boundary` or GeoJSON
  `geometry`. `color` and `base_elevation` are optional; the base elevation
  defaults to the assigned plot's height (the top surface). An explicit base
  elevation below the assigned plot height is rejected.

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
meshes use `building_id` as their scene name and are included in GLB exports.

## 8. 3D Visualization and Materials

The module uses different colours to distinguish plot surfaces, bottom faces, side faces, boundaries and roads.

- Plot surfaces use their configured colours.
- Plot boundaries are generated as separate 3D meshes.
- Road surfaces use an asphalt-grey appearance.
- Road edges use a darker appearance.

These features improve plot separation and overall 3D visualization.

## 9. GLB Export

Generated 3D models are exported in GLB format.

The export workflow is tested for:

- 3D geometry.
- Plot coordinate preservation.
- Multiple face colours.
- Successful GLB generation.

The generated models can be inspected using web-based 3D viewers such as [3DViewer](https://3dviewer.net/).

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
