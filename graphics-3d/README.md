# LANDGEN 3D Graphics Module

The graphics module reads a validated local-metre boundary and optional layout
data, creates separate land, plot, road, park, and setback surfaces, and exports
a GLB model. Plot outlines are visual overlays and do not alter plot dimensions.
Backend integration and standalone usage both call the same generation function
and CLI.

## Input format

The JSON input must provide a `land_id`, `coordinate_system` set to
`"local_meters"`, `units` set to `"meters"`, and a closed `boundary` containing
at least four `[x, y]` coordinate pairs. The backend writes this format after
validating and projecting the original EPSG:4326 boundary.

## Standalone CLI

Run from this directory in a Python environment containing the graphics
dependencies:

```powershell
python .\src\main.py --input-json rectangular_land.json --output-glb .\output\rectangular_land_model.glb
```

A relative input filename is resolved under `samples`; the output path is
resolved from the current working directory. With no arguments, the CLI
continues to process the existing `backend_land.json` sample and writes the
model to `output`. Generated meshes retain the input local-metre coordinate
origin so the frontend camera, selection highlights, boundary, and layout
surfaces share the same coordinates.

## Backend integration

The backend starts `src\main.py` as a subprocess using the backend's Python
interpreter and explicit JSON/GLB paths. It writes the input JSON to
`samples\<land_id>.json`, then publishes the exported model as
`output\<land_id>_model.glb`. The API exposes model downloads at
`/api/v1/lands/{land_id}/model`; see [the backend README](../backend/README.md)
for setup and endpoint details.

The land base uses a 0.5 metre extrusion thickness. When a building height is
provided, each plot is also extruded into a building mass. Subdivision remains
the backend's responsibility; the graphics module renders the supplied layout.

## Tests

From the repository root with the project's Python environment active:

```powershell
python -m pytest -q graphics-3d/tests
```