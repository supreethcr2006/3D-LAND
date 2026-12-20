# 3D Graphics Validation Report

## 1. Files Reviewed

- `src/plot_generator.py`
- `src/coordinate_utils.py`
- `src/land_model.py`
- `src/main.py`
- `tests/test_main.py`
- `tests/test_plot_generator.py`
- Graphics samples and existing GLB outputs

## 2. Features Validated

- Rectangular and irregular plot extrusion
- Plot, road, park, common-area, setback, buildable-area and building meshes
- API/backend JSON compatibility
- X/Y coordinate preservation and Z elevation
- GLB export and reload
- Mesh names, finite coordinates and boundary elevation
- Blender 5.3 import and top, isometric, and side/elevation rendering

## 3. Test Cases Executed

- Complete graphics suite: `python -m pytest tests/ -q`
- Python compilation: `python -m compileall -q src tests`
- Whitespace validation: `git diff --check`
- GLB reload and numerical bounds checks
- Blender 5.3 import, bounds checks, and visual previews

Final results: **53 passed, 0 failed, 0 skipped**; Python compilation passed;
`git diff --check` passed.

## 4. Blender Visual Inspection

Blender 5.3.0 imported the validation GLBs and generated previews under
`output/blender_validation/`. The multi-plot, park/common-area, and building
previews showed the expected placement and non-empty meshes.

The corrected rectangular and irregular single-land GLBs were each imported
into Blender 5.3.0 and checked in world space:

- Rectangular: `[[0, 0, 0], [20, 10, 0.5]]`
- Irregular: `[[0, 0, 0], [20, 16, 0.5]]`

Both footprints lie in the XY plane, with the 0.5 m extrusion along Z. Top,
isometric, and side/elevation previews were visually inspected for both.

## 5. Geometry Comparison

Historical sources disagree: the stashed GLB showed approximately 0.04 m wide,
0.03 m high boundaries on plot tops, while historical Python source used 0.12 m
wide, ground-to-`height+0.08` walls. This report does not treat the stashed GLB
or the historical source alone as authoritative.

The current graphics requirement and implementation define boundaries as 0.04 m
wide, 0.03 m high outlines at each plot's top surface. The corrected
implementation replaces any full-height wall behavior with that top outline.

The corrected irregular layout now reports boundary Z ranges:

- PLOT_001: 0.50-0.53 m
- PLOT_002: 0.70-0.73 m
- PLOT_003: 0.40-0.43 m
- PLOT_004: 0.60-0.63 m

## 6. Problems Discovered

- Plot boundaries were full-height instead of thin top outlines.
- Single-land GLBs were exported from Z-up mesh coordinates without the
  Z-up-to-glTF-Y-up conversion used by the multi-plot exporter. Blender therefore
  interpreted the land footprint as vertical.
- Historical validation GLBs with earlier geometry or orientation remain in
  `output/` and were not overwritten.

## 7. Fixes Implemented

- Changed plot boundaries to 0.04 m width and 0.03 m height, positioned on top
  of the configured plot surface.
- Preserved single-land local coordinate origins.
- Updated `export_3d_land()` to apply the -90° X-axis conversion to an export
  copy. The original in-memory mesh and materials remain unchanged.
- Added regression tests for boundary placement and single-land origin
  preservation, correct GLB orientation and dimensions, and source-mesh
  immutability.
- Generated separate validation GLBs for rectangular, irregular, large,
  park/common-area, building and backend layouts.
- Generated corrected single-land GLBs and top, isometric, and side/elevation
  previews.

## 8. Separate Validation Outputs

- `output/boundary_fixed_irregular_validation.glb`
- `output/rectangular_layout_validation.glb`
- `output/large_layout_validation.glb`
- `output/park_common_area_validation.glb`
- `output/building_layout_validation.glb`
- `output/backend_layout_validation.glb`
- `output/backend_rotated_boundary_fixed_validation.glb`
- `output/rectangular_land_validation.glb`
- `output/irregular_land_validation.glb`
- `output/blender_validation/*_preview.png`
- `output/blender_validation/rectangular_land_orientation_fixed.glb`
- `output/blender_validation/irregular_land_orientation_fixed.glb`
- `output/blender_validation/orientation_fixed/rectangular_land_orientation_fixed_top.png`
- `output/blender_validation/orientation_fixed/rectangular_land_orientation_fixed_isometric.png`
- `output/blender_validation/orientation_fixed/rectangular_land_orientation_fixed_side.png`
- `output/blender_validation/orientation_fixed/irregular_land_orientation_fixed_top.png`
- `output/blender_validation/orientation_fixed/irregular_land_orientation_fixed_isometric.png`
- `output/blender_validation/orientation_fixed/irregular_land_orientation_fixed_side.png`

## 9. Remaining Issues

- The historical `irregular_validation.glb`, `large_multi_plot_validation.glb`,
  `backend_land_validation.glb`, and `backend_rotated_validation.glb` still
  contain the old ground-height boundary behavior. They are retained unchanged
  for comparison and are not considered corrected outputs.
- Earlier `rectangular_land_validation.glb` and `irregular_land_validation.glb`
  are pre-fix single-land exports. The `*_orientation_fixed.glb` files above
  are the corrected outputs; the earlier files remain unchanged.
- No confirmed graphics/API contract incompatibility was found in the tested
  backend JSON sample.
