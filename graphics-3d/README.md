# LANDGEN 3D Graphics Module

## 1. Project Overview

The LANDGEN 3D Graphics Module converts validated land boundaries and multiple plot layouts into 3D models.

It uses Python, Shapely and Trimesh to process polygon geometry, generate 3D meshes, visualize plot boundaries, create connected road networks and export models in GLB format.

The module supports standalone usage and backend integration.

## 2. Features

- JSON land-data loading and validation.
- Coordinate handling using local metres.
- 3D land and plot extrusion.
- Multiple plot generation.
- Regular and irregular plot geometry support.
- Plot boundary visualization.
- Connected road network generation.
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

All coordinates use the local-metre coordinate system.

### Sample JSON files

- `samples/multi_plot_layout.json` – regular layout with four plots.
- `samples/irregular_multi_plot_layout.json` – layout containing irregular plot geometry.
- `samples/large_multi_plot_layout.json` – larger layout containing nine plots and four roads.

## 6. Single Land Generation

Run the existing single-land workflow:

```powershell
python .\src\main.py --input-json rectangular_land.json --output-glb .\output\rectangular_land_model.glb
```

A relative input filename is resolved under `samples`. The output path is resolved from the current working directory.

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

The workflow generates individual plot meshes, plot boundaries and connected road network meshes.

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

The backend starts `src/main.py` as a subprocess using the backend's Python interpreter and explicit JSON/GLB paths.

It writes the input JSON to `samples/<land_id>.json`, then publishes the exported model as `output/<land_id>_model.glb`.

The API exposes model downloads at:

```text
/api/v1/lands/{land_id}/model
```

See the backend README (`../backend/README.md`) for setup and endpoint details.

The existing single-land workflow uses a 0.5 metre extrusion thickness. Multiple plot layouts use the individual heights specified in their JSON input.

No building generation or land subdivision is performed.

## 11. Automated Testing

Run the multi-plot test suite from the `graphics-3d` directory:

```powershell
python -m pytest tests/test_plot_generator.py -v
```

The test suite currently contains 12 tests covering:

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

## 12. Output

The module generates 3D land models in GLB format.

These models support 3D visualization and further frontend integration.