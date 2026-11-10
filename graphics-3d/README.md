# LANDGEN 3D Graphics Module

The graphics module reads a validated local-metre boundary, extrudes it into a
3D land parcel, and exports a GLB model. Backend integration and standalone
usage both call the same generation function and CLI.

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
model to `output`.

## Backend integration

The backend starts `src\main.py` as a subprocess using the backend's Python
interpreter and explicit JSON/GLB paths. It writes the input JSON to
`samples\<land_id>.json`, then publishes the exported model as
`output\<land_id>_model.glb`. The API exposes model downloads at
`/api/v1/lands/{land_id}/model`; see [the backend README](../backend/README.md)
for setup and endpoint details.

The generated land uses the existing 0.5 metre extrusion thickness. No
building generation or land subdivision is performed.

## Tests

From the repository root with the backend development environment active:

```powershell
Set-Location .\graphics-3d
python -m pytest -q tests\test_main.py
```