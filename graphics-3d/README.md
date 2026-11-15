# LANDGEN 3D Graphics Module

## 1. Project Overview

The LANDGEN 3D Graphics Module converts validated land boundaries and multiple plot layouts into 3D models.

It uses Python, Shapely and Trimesh to process polygon geometry, generate 3D meshes, visualize plot boundaries, create connected road networks and export models in GLB format.

The module supports both standalone usage and backend integration.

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
- Preservation of mesh names and coordinate positions.
- Automated geometry and export testing.

## 3. Technologies Used

- Python
- Shapely – polygon geometry processing.
- Trimesh – 3D mesh creation and GLB export.
- Pytest – automated testing.

## 4. Installation

Open a terminal in the `graphics-3d` directory.

Install the required dependencies:

```powershell
pip install -r requirements.txt
```

## 5. Input Format

The module uses JSON input files.

For the single-land workflow, the JSON input must provide:

- `land_id`
- `coordinate_system` set to `local_meters`
- `units` set to `meters`
- `boundary` containing closed polygon coordinates.

For multiple plot layouts, the input contains:

- `layout_id`
- `coordinate_system`
- `units`
- `plots` containing plot IDs, polygon boundaries, heights and colours.
- `roads` containing road IDs, polygon boundaries, heights and colours.

All coordinates use the local-metre coordinate system.

Sample files:

- `samples/multi_plot_layout.json`
- `samples/irregular_multi_plot_layout.json`

## 6. Standalone CLI – Single Land Generation

Run the following command from the `graphics-3d` directory:

```powershell
python .\src\main.py --input-json rectangular_land.json --output-glb .\output\rectangular_land_model.glb
```

A relative input filename is resolved under `samples`. The output path is resolved from the current working directory.

With no arguments, the CLI continues to process the existing `backend_land.json` sample and writes the model to `output`.

## 7. Multiple Plot Generation

The multiple plot generation workflow is implemented in `src/plot_generator.py`.

To generate a 3D model using the irregular sample layout, run:

```powershell
python -c "from src.plot_generator import generate_layout; generate_layout('samples/irregular_multi_plot_layout.json', 'output/irregular_multi_plot_layout.glb')"
```

The workflow generates:

- Four 3D plot meshes.
- Four plot boundary meshes.
- One connected road network mesh.

The generated model contains nine 3D objects.

## 8. 3D Visualization and Materials

The module uses different colours to distinguish plot surfaces, bottom faces, side faces, boundaries and roads.

Road surfaces use an asphalt-grey appearance, with darker road edges.

Plot boundaries are generated as separate 3D meshes to make plot separation visible.

## 9. GLB Export

Generated 3D models are exported in GLB format.

The exported models preserve:

- Mesh names.
- 3D geometry.
- Original plot coordinate positions.
- Face colours.

The generated GLB files can be inspected using web-based 3D viewers such as [3DViewer](https://3dviewer.net/).

Example output:

```text
output/
    irregular_multi_plot_layout.glb
    multi_plot_layout.glb
```

## 10. Backend Integration

The backend starts `src/main.py` as a subprocess using the backend's Python interpreter and explicit JSON/GLB paths.

It writes the input JSON to `samples/<land_id>.json`, then publishes the exported model as `output/<land_id>_model.glb`.

The API exposes model downloads at:

```text
/api/v1/lands/{land_id}/model
```

See the [backend README](../backend/README.md) for setup and endpoint details.

The existing single-land workflow uses a 0.5 metre extrusion thickness. Multiple plot layouts use the individual heights specified in their JSON input.

No building generation or land subdivision is performed.

## 11. Automated Testing

Run the tests from the `graphics-3d` directory.

For multiple plot generation and GLB export:

```powershell
python -m pytest tests/test_plot_generator.py -v
```

For the existing single-land workflow:

```powershell
python -m pytest -q tests/test_main.py
```

The multi-plot test suite currently contains nine tests covering:

1. Loading multiple plots and roads.
2. Plot areas and extrusion heights.
3. 3D object generation.
4. Connected road network generation.
5. GLB export.
6. Irregular plot area and height.
7. Irregular plot mesh geometry.
8. GLB coordinate preservation.
9. GLB face-colour preservation.

## 12. Output

The module generates 3D land models in GLB format.

These models can be used for 3D visualization and further frontend integration.