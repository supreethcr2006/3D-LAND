
import json
from pathlib import Path

import pytest
import trimesh

from plot_generator import (
    load_layout_data,
    generate_3d_layout,
    export_layout,
    create_road_network,
    create_plot_boundary,
    create_building_mesh,
)

BASE_DIR = Path(__file__).resolve().parent.parent

SAMPLE_FILE = BASE_DIR / "samples" / "multi_plot_layout.json"

IRREGULAR_SAMPLE_FILE = (
    BASE_DIR / "samples" / "irregular_multi_plot_layout.json"
)


def _write_layout(tmp_path, layout, filename="building_layout.json"):
    input_file = tmp_path / filename
    input_file.write_text(json.dumps(layout), encoding="utf-8")
    return input_file


def _building_layout(buildings, plots=None, roads=None, parks=None):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]],
        "plots": plots
        if plots is not None
        else [
            {
                "plot_id": "PLOT_001",
                "boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
            }
        ],
        "roads": roads or [],
        "buildings": buildings,
    }
    if parks is not None:
        layout["parks"] = parks
    return layout


def test_load_multiple_plots_and_roads():
    layout = load_layout_data(SAMPLE_FILE)

    assert len(layout["plots"]) == 4
    assert len(layout["roads"]) == 2


def test_load_rejects_invalid_plot_geometry_without_repairing(tmp_path):
    invalid_plot = {
        "plot_id": "PLOT_INVALID",
        "boundary": [[0, 0], [10, 10], [0, 10], [10, 0], [0, 0]],
    }
    layout = _building_layout([], plots=[invalid_plot])

    with pytest.raises(ValueError, match="Invalid plot geometry"):
        load_layout_data(_write_layout(tmp_path, layout))


def test_load_rejects_invalid_land_boundary_without_repairing(tmp_path):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [10, 10], [0, 10], [10, 0], [0, 0]],
        "plots": [],
    }

    with pytest.raises(ValueError, match="Invalid land boundary"):
        load_layout_data(_write_layout(tmp_path, layout))


def test_plot_boundary_sits_on_top_of_plot_surface():
    layout = load_layout_data(SAMPLE_FILE)
    plot = layout["plots"][0]

    boundary = create_plot_boundary(plot["polygon"], plot["height"])
    bounds = boundary.bounds

    assert boundary is not None
    assert boundary.metadata["units"] == "meters"
    assert bounds[0, 2] >= plot["height"]
    assert abs(bounds[1, 2] - (plot["height"] + 0.03)) < 1e-6
    assert abs(bounds[0, 0] - plot["polygon"].bounds[0]) >= 0.019
    assert abs(bounds[1, 0] - plot["polygon"].bounds[2]) >= 0.019


def test_backend_rotated_layout_dimensions_and_boundary_elevation(tmp_path):
    backend_file = BASE_DIR / "samples" / "backend_land.json"
    layout = load_layout_data(backend_file)

    assert layout["selected_orientation"] == "rotated"
    assert len(layout["plots"]) == 4

    for plot in layout["plots"]:
        bounds = plot["polygon"].bounds
        width = bounds[2] - bounds[0]
        length = bounds[3] - bounds[1]
        assert sorted((width, length)) == [3.0, 4.0]

    road = layout["roads"][0]["polygon"]
    assert road.bounds == pytest.approx((0.0, 5.0, 12.0, 7.0))

    scene = generate_3d_layout(layout)
    output_file = tmp_path / "backend_rotated_boundary_fixed_validation.glb"
    export_layout(scene, output_file)
    loaded = trimesh.load(output_file, force="scene")

    for plot in layout["plots"]:
        plot_id = plot["plot_id"]
        boundary = loaded.geometry[f"{plot_id}_BOUNDARY"]
        assert boundary.bounds[0, 2] >= 0.5
        assert boundary.bounds[1, 2] <= 0.53


def test_plot_heights_and_areas():
    layout = load_layout_data(SAMPLE_FILE)

    expected_heights = [0.5, 0.7, 0.4, 0.6]

    for plot, expected_height in zip(
        layout["plots"], expected_heights
    ):
        assert plot["polygon"].area == 100
        assert plot["height"] == expected_height


def test_generate_nine_3d_objects():
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 9


def test_connected_road_network():
    layout = load_layout_data(SAMPLE_FILE)

    road_networks = create_road_network(
        layout["roads"]
    )

    assert len(road_networks) == 1

    assert (
        road_networks[0]["name"]
        == "ROAD_NETWORK_ROAD_001_ROAD_002_1"
    )

    assert road_networks[0]["mesh"].is_watertight


def test_export_glb(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "test_layout.glb"

    export_layout(scene, output_file)

    assert output_file.exists()

    loaded_scene = trimesh.load(output_file)

    assert len(loaded_scene.geometry) == 9

    assert (
        "ROAD_NETWORK_ROAD_001_ROAD_002_1"
        in loaded_scene.geometry
    )


def test_irregular_plot_area_and_height():
    layout = load_layout_data(IRREGULAR_SAMPLE_FILE)

    plot = layout["plots"][0]

    assert plot["polygon"].area == 92
    assert plot["height"] == 0.5


def test_irregular_plot_3d_mesh():
    layout = load_layout_data(IRREGULAR_SAMPLE_FILE)

    scene = generate_3d_layout(layout)

    mesh = scene.geometry["PLOT_001"]

    assert len(mesh.vertices) == 10
    assert len(mesh.faces) == 16
    assert mesh.volume == pytest.approx(46.0)

def test_glb_preserves_plot_coordinates(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "coordinate_test.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    plot = loaded_scene.geometry["PLOT_001"]

    assert plot.bounds[0][0] == pytest.approx(0)
    assert plot.bounds[0][1] == pytest.approx(0)
    assert plot.bounds[1][0] == pytest.approx(10)
    assert plot.bounds[1][1] == pytest.approx(10)


def test_glb_preserves_multiple_face_colors(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "material_test.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    plot = loaded_scene.geometry["PLOT_001"]
    road = loaded_scene.geometry[
        "ROAD_NETWORK_ROAD_001_ROAD_002_1"
    ]

    assert len(set(map(tuple, plot.visual.face_colors.tolist()))) > 1
    assert len(set(map(tuple, road.visual.face_colors.tolist()))) > 1

def test_intersecting_roads_with_different_colors_merge():
    from shapely.geometry import box

    roads = [
        {
            "road_id": "ROAD_A",
            "width_height": 0.08,
            "color": [100, 100, 100, 255],
            "polygon": box(0, 4, 10, 6),
        },
        {
            "road_id": "ROAD_B",
            "width_height": 0.08,
            "color": [150, 150, 150, 255],
            "polygon": box(4, 0, 6, 10),
        },
    ]

    road_networks = create_road_network(roads)

    assert len(road_networks) == 1

    road_mesh = road_networks[0]["mesh"]

    assert road_mesh.is_watertight
    assert road_mesh.volume == pytest.approx(0.08 * 36)
    assert set(road_mesh.metadata["road_ids"]) == {
        "ROAD_A",
        "ROAD_B",
    }

def test_large_layout_generates_nineteen_objects():
    large_file = BASE_DIR / "samples" / "large_multi_plot_layout.json"
    layout = load_layout_data(large_file)

    assert len(layout["plots"]) == 9
    assert len(layout["roads"]) == 4

    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 19

    road_names = [
        name for name in scene.geometry
        if name.startswith("ROAD_NETWORK_")
    ]

    assert len(road_names) == 1


def test_large_layout_glb_export_preserves_objects(tmp_path):
    large_file = BASE_DIR / "samples" / "large_multi_plot_layout.json"

    layout = load_layout_data(large_file)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "large_layout.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    assert output_file.exists()
    assert len(loaded_scene.geometry) == 19
    assert "PLOT_001" in loaded_scene.geometry

    road_names = [
        name for name in loaded_scene.geometry
        if name.startswith("ROAD_NETWORK_")
    ]

    assert len(road_names) == 1

def test_backend_json_loads_all_geometry():
    backend_file = BASE_DIR / "samples" / "backend_land.json"
    layout = load_layout_data(backend_file)

    assert len(layout["plots"]) == 4
    assert len(layout["roads"]) == 1
    assert layout["land_polygon"].area == pytest.approx(144)
    assert layout["roads"][0]["polygon"].area == pytest.approx(24)
    assert layout["setbacks"]["polygon"].area == pytest.approx(40)
    assert layout["buildable_polygon"].area == pytest.approx(80)


def test_backend_layout_glb_export_preserves_all_objects(tmp_path):
    backend_file = BASE_DIR / "samples" / "backend_land.json"
    layout = load_layout_data(backend_file)
    scene = generate_3d_layout(layout)

    assert len(scene.geometry) == 12

    output_file = tmp_path / "backend_land.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file, force="scene")

    assert output_file.exists()
    assert len(loaded_scene.geometry) == 12
    assert "LAND_BASE" in loaded_scene.geometry
    assert "SETBACK_ZONES" in loaded_scene.geometry
    assert "BUILDABLE_AREAS" in loaded_scene.geometry
    assert "ROAD_NETWORK_ROAD_BACKEND_1" in loaded_scene.geometry


def test_shared_areas_load_as_valid_individual_polygons():
    sample_file = BASE_DIR / "samples" / "park_common_area_layout.json"
    layout = load_layout_data(sample_file)

    assert [area["mesh_name"] for area in layout["shared_areas"]] == [
        "PARK_001",
        "COMMON_AREA_001",
    ]
    assert layout["shared_areas"][0]["polygon"].area == pytest.approx(70)
    assert layout["shared_areas"][1]["polygon"].area == pytest.approx(60)


def test_shared_area_mesh_names_colors_and_coordinates():
    sample_file = BASE_DIR / "samples" / "park_common_area_layout.json"
    layout = load_layout_data(sample_file)
    scene = generate_3d_layout(layout)

    park = scene.geometry["PARK_001"]
    common_area = scene.geometry["COMMON_AREA_001"]

    assert park.is_watertight
    assert common_area.is_watertight
    assert park.bounds[0] == pytest.approx([13, 2, 0])
    assert park.bounds[1] == pytest.approx([24, 10, 0.04])
    assert common_area.bounds[0] == pytest.approx([13, 12, 0])
    assert common_area.bounds[1] == pytest.approx([23, 18, 0.04])
    assert set(map(tuple, park.visual.face_colors.tolist())) != set(
        map(tuple, common_area.visual.face_colors.tolist())
    )
    assert park.metadata["material_type"] == "park"
    assert common_area.metadata["material_type"] == "common_area"


def test_shared_areas_are_exported_to_glb_with_names_and_coordinates(tmp_path):
    sample_file = BASE_DIR / "samples" / "park_common_area_layout.json"
    layout = load_layout_data(sample_file)
    scene = generate_3d_layout(layout)
    output_file = tmp_path / "parks_and_common_areas.glb"

    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file, force="scene")

    assert "PARK_001" in loaded_scene.geometry
    assert "COMMON_AREA_001" in loaded_scene.geometry
    assert loaded_scene.geometry["PARK_001"].bounds == pytest.approx(
        scene.geometry["PARK_001"].bounds
    )
    assert loaded_scene.geometry["COMMON_AREA_001"].bounds == pytest.approx(
        scene.geometry["COMMON_AREA_001"].bounds
    )
    park_colors = set(
        map(
            tuple,
            loaded_scene.geometry["PARK_001"].visual.face_colors.tolist(),
        )
    )
    common_area_colors = set(
        map(
            tuple,
            loaded_scene.geometry["COMMON_AREA_001"].visual.face_colors.tolist(),
        )
    )
    assert park_colors != common_area_colors


def test_invalid_shared_area_polygon_is_rejected(tmp_path):
    invalid_layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": [],
        "parks": [
            {
                "area_id": "PARK_INVALID",
                "boundary": [[0, 0], [4, 4], [0, 4], [4, 0], [0, 0]],
            }
        ],
    }
    input_file = tmp_path / "invalid_shared_area.json"
    input_file.write_text(json.dumps(invalid_layout), encoding="utf-8")

    with pytest.raises(ValueError, match="Invalid parks geometry"):
        load_layout_data(input_file)


def test_shared_area_boolean_color_channel_is_rejected(tmp_path):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": [],
        "parks": [
            {
                "area_id": "PARK_BOOLEAN_COLOR",
                "boundary": [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
                "color": [True, 100, 100, 255],
            }
        ],
    }

    with pytest.raises(ValueError, match="Invalid color for PARK_BOOLEAN_COLOR"):
        load_layout_data(_write_layout(tmp_path, layout))


def test_shared_area_boolean_height_is_rejected(tmp_path):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": [],
        "parks": [
            {
                "area_id": "PARK_BOOLEAN_HEIGHT",
                "boundary": [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
                "height": True,
            }
        ],
    }
    parsed_layout = load_layout_data(_write_layout(tmp_path, layout))

    with pytest.raises(
        ValueError, match="Shared area PARK_BOOLEAN_HEIGHT height must be positive"
    ):
        generate_3d_layout(parsed_layout)


def test_shared_area_overlap_with_plot_is_rejected(tmp_path):
    invalid_layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": [
            {
                "plot_id": "PLOT_001",
                "boundary": [[0, 0], [5, 0], [5, 5], [0, 5], [0, 0]],
            }
        ],
        "parks": [
            {
                "area_id": "PARK_001",
                "boundary": [[4, 4], [8, 4], [8, 8], [4, 8], [4, 4]],
            }
        ],
    }
    input_file = tmp_path / "overlapping_shared_area.json"
    input_file.write_text(json.dumps(invalid_layout), encoding="utf-8")

    with pytest.raises(ValueError, match="PARK_001 overlaps PLOT_001"):
        load_layout_data(input_file)


@pytest.mark.parametrize(
    ("layout_fields", "error_message"),
    [
        (
            {
                "roads": [
                    {
                        "road_id": "ROAD_001",
                        "boundary": [[3, 0], [5, 0], [5, 10], [3, 10], [3, 0]],
                    }
                ],
                "parks": [
                    {
                        "area_id": "PARK_001",
                        "boundary": [[4, 2], [8, 2], [8, 6], [4, 6], [4, 2]],
                    }
                ],
            },
            "PARK_001 overlaps ROAD_001",
        ),
        (
            {
                "common_areas": [
                    {
                        "area_id": "COMMON_AREA_001",
                        "boundary": [[1, 1], [5, 1], [5, 5], [1, 5], [1, 1]],
                    },
                    {
                        "area_id": "COMMON_AREA_002",
                        "boundary": [[4, 4], [8, 4], [8, 8], [4, 8], [4, 4]],
                    },
                ]
            },
            "COMMON_AREA_002 overlaps COMMON_AREA_001",
        ),
        (
            {
                "parks": [
                    {
                        "area_id": "PARK_001",
                        "boundary": [[8, 8], [12, 8], [12, 12], [8, 12], [8, 8]],
                    }
                ]
            },
            "PARK_001 extends outside the land boundary",
        ),
    ],
)
def test_shared_area_road_area_and_land_overlap_validation(
    tmp_path, layout_fields, error_message
):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        "plots": [],
        **layout_fields,
    }
    input_file = tmp_path / "overlapping_shared_area.json"
    input_file.write_text(json.dumps(layout), encoding="utf-8")

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(input_file)


def test_multipolygon_park_generates_one_mesh_and_exports_both_components(tmp_path):
    layout_data = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [12, 0], [12, 8], [0, 8], [0, 0]],
        "plots": [],
        "parks": [
            {
                "area_id": "PARK_MULTIPART",
                "geometry": {
                    "type": "MultiPolygon",
                    "coordinates": [
                        [[[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]]],
                        [[[6, 2], [9, 2], [10, 4], [8, 6], [6, 5], [6, 2]]],
                    ],
                },
            }
        ],
    }
    input_file = tmp_path / "multipolygon_park.json"
    input_file.write_text(json.dumps(layout_data), encoding="utf-8")

    layout = load_layout_data(input_file)
    scene = generate_3d_layout(layout)
    park = scene.geometry["PARK_MULTIPART"]
    output_file = tmp_path / "multipolygon_park.glb"

    assert len([name for name in scene.geometry if name == "PARK_MULTIPART"]) == 1
    assert len(park.split(only_watertight=False)) == 2
    assert park.bounds[0] == pytest.approx([1, 1, 0])
    assert park.bounds[1] == pytest.approx([10, 6, 0.04])

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    assert "PARK_MULTIPART" in loaded_scene.geometry
    exported_park = loaded_scene.geometry["PARK_MULTIPART"]
    assert len(exported_park.split(only_watertight=False)) == 2
    assert exported_park.bounds[0] == pytest.approx(park.bounds[0])
    assert exported_park.bounds[1] == pytest.approx(park.bounds[1])


def test_duplicate_shared_area_mesh_ids_are_rejected(tmp_path):
    layout_data = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": [],
        "parks": [
            {
                "area_id": "PARK_DUPLICATE",
                "boundary": [[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]],
            }
        ],
        "common_areas": [
            {
                "area_id": "PARK_DUPLICATE",
                "boundary": [[4, 0], [6, 0], [6, 2], [4, 2], [4, 0]],
            }
        ],
    }
    input_file = tmp_path / "duplicate_shared_area_ids.json"
    input_file.write_text(json.dumps(layout_data), encoding="utf-8")

    with pytest.raises(ValueError, match="mesh names must be unique"):
        load_layout_data(input_file)


@pytest.mark.parametrize(
    ("area_id", "plots", "roads"),
    [
        (
            "PLOT_001",
            [
                {
                    "plot_id": "PLOT_001",
                    "boundary": [[0, 0], [3, 0], [3, 3], [0, 3], [0, 0]],
                }
            ],
            [],
        ),
        (
            "ROAD_NETWORK_ROAD_001_1",
            [],
            [
                {
                    "road_id": "ROAD_001",
                    "boundary": [[0, 0], [2, 0], [2, 8], [0, 8], [0, 0]],
                }
            ],
        ),
    ],
)
def test_shared_area_name_conflicting_with_plot_or_road_is_rejected(
    tmp_path, area_id, plots, roads
):
    layout_data = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "plots": plots,
        "roads": roads,
        "parks": [
            {
                "area_id": area_id,
                "boundary": [[5, 1], [8, 1], [8, 4], [5, 4], [5, 1]],
            }
        ],
    }
    input_file = tmp_path / "conflicting_shared_area_name.json"
    input_file.write_text(json.dumps(layout_data), encoding="utf-8")
    layout = load_layout_data(input_file)

    with pytest.raises(ValueError, match="Duplicate scene geometry name"):
        generate_3d_layout(layout)


def test_single_building_mesh_extrudes_at_configured_position(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_001",
                "plot_id": "PLOT_001",
                "boundary": [[2, 2], [4, 2], [4, 5], [2, 5], [2, 2]],
                "height": 4.0,
                "base_elevation": 1.25,
                "color": [175, 85, 65, 255],
            }
        ]
    )
    layout = load_layout_data(_write_layout(tmp_path, layout_data))
    scene = generate_3d_layout(layout)
    building = scene.geometry["BUILDING_001"]

    assert building.is_watertight
    assert building.bounds[0] == pytest.approx([2, 2, 1.25])
    assert building.bounds[1] == pytest.approx([4, 5, 5.25])
    assert building.metadata["building_id"] == "BUILDING_001"
    assert building.metadata["plot_id"] == "PLOT_001"
    assert building.metadata["units"] == "meters"
    assert building.metadata["material_type"] == "building"


def test_multiple_buildings_keep_unique_names_heights_and_colors():
    sample_file = BASE_DIR / "samples" / "building_layout.json"
    layout = load_layout_data(sample_file)
    scene = generate_3d_layout(layout)

    first = scene.geometry["BUILDING_001"]
    second = scene.geometry["BUILDING_002"]
    assert first.bounds[0][2] == pytest.approx(0.5)
    assert first.bounds[1][2] == pytest.approx(6.5)
    assert second.bounds[0][2] == pytest.approx(0.7)
    assert second.bounds[1][2] == pytest.approx(9.7)
    assert first.bounds[0][:2] == pytest.approx([2, 2])
    assert second.bounds[0][:2] == pytest.approx([18, 2])
    assert first.metadata["height"] == 6
    assert second.metadata["height"] == 9
    assert first.metadata["base_elevation"] == pytest.approx(0.5)
    assert second.metadata["base_elevation"] == pytest.approx(0.7)
    assert first.metadata["top_color"] != second.metadata["top_color"]


def test_building_base_elevation_below_plot_height_is_rejected(tmp_path):
    building = {
        "building_id": "BUILDING_TOO_LOW",
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
        "height": 5,
        "base_elevation": 0.49,
    }

    with pytest.raises(ValueError, match="cannot be lower than assigned plot"):
        load_layout_data(_write_layout(tmp_path, _building_layout([building])))


@pytest.mark.parametrize(
    ("geometry_fields", "height", "error_message"),
    [
        (
            {"boundary": [[1, 1], [5, 5], [1, 5], [5, 1], [1, 1]]},
            4,
            "Invalid building geometry",
        ),
        (
            {"geometry": {"type": "LineString", "coordinates": [[1, 1], [5, 5]]}},
            4,
            "Invalid building geometry",
        ),
        (
            {"boundary": [[1, 1], [5, 1], [5, 5], [1, 5], [1, 1]]},
            0,
            "height must be positive and finite",
        ),
        (
            {"boundary": [[1, 1], [5, 1], [5, 5], [1, 5], [1, 1]]},
            float("nan"),
            "height must be positive and finite",
        ),
        (
            {"boundary": [[1, 1], [5, 1], [5, 5], [1, 5], [1, 1]]},
            float("inf"),
            "height must be positive and finite",
        ),
    ],
)
def test_invalid_building_geometry_or_height_is_rejected(
    tmp_path, geometry_fields, height, error_message
):
    building = {
        "building_id": "BUILDING_INVALID",
        "plot_id": "PLOT_001",
        "height": height,
        **geometry_fields,
    }
    input_file = _write_layout(tmp_path, _building_layout([building]))

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(input_file)


def test_building_outside_assigned_plot_is_rejected(tmp_path):
    building = {
        "building_id": "BUILDING_OUTSIDE",
        "plot_id": "PLOT_001",
        "boundary": [[8, 8], [12, 8], [12, 12], [8, 12], [8, 8]],
        "height": 4,
    }
    input_file = _write_layout(tmp_path, _building_layout([building]))

    with pytest.raises(ValueError, match="outside assigned plot PLOT_001"):
        load_layout_data(input_file)


def test_building_outside_land_boundary_is_rejected(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_OUTSIDE_LAND",
                "plot_id": "PLOT_001",
                "boundary": [[8, 8], [12, 8], [12, 9], [8, 9], [8, 8]],
                "height": 4,
            }
        ],
        plots=[
            {
                "plot_id": "PLOT_001",
                "boundary": [[0, 0], [15, 0], [15, 15], [0, 15], [0, 0]],
            }
        ],
    )
    layout_data["land_boundary"] = [
        [0, 0], [10, 0], [10, 10], [0, 10], [0, 0]
    ]

    with pytest.raises(ValueError, match="outside the land boundary"):
        load_layout_data(_write_layout(tmp_path, layout_data))


@pytest.mark.parametrize(
    ("roads", "parks", "error_message"),
    [
        (
            [
                {
                    "road_id": "ROAD_001",
                    "boundary": [[4, 0], [6, 0], [6, 10], [4, 10], [4, 0]],
                }
            ],
            None,
            "overlaps road ROAD_001",
        ),
        (
            [],
            [
                {
                    "area_id": "PARK_001",
                    "boundary": [[4, 4], [7, 4], [7, 7], [4, 7], [4, 4]],
                }
            ],
            "overlaps shared area PARK_001",
        ),
    ],
)
def test_building_road_and_park_overlap_is_rejected(
    tmp_path, roads, parks, error_message
):
    building = {
        "building_id": "BUILDING_001",
        "plot_id": "PLOT_001",
        "boundary": [[3, 3], [6, 3], [6, 6], [3, 6], [3, 3]],
        "height": 5,
    }
    input_file = _write_layout(
        tmp_path, _building_layout([building], roads=roads, parks=parks)
    )

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(input_file)


def test_overlapping_buildings_on_same_plot_are_rejected(tmp_path):
    buildings = [
        {
            "building_id": "BUILDING_001",
            "plot_id": "PLOT_001",
            "boundary": [[1, 1], [5, 1], [5, 5], [1, 5], [1, 1]],
            "height": 5,
        },
        {
            "building_id": "BUILDING_002",
            "plot_id": "PLOT_001",
            "boundary": [[4, 4], [8, 4], [8, 8], [4, 8], [4, 4]],
            "height": 8,
        },
    ]
    input_file = _write_layout(tmp_path, _building_layout(buildings))

    with pytest.raises(ValueError, match="BUILDING_002 overlaps building BUILDING_001"):
        load_layout_data(input_file)


def test_duplicate_building_ids_are_rejected(tmp_path):
    buildings = [
        {
            "building_id": "BUILDING_DUPLICATE",
            "plot_id": "PLOT_001",
            "boundary": [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]],
            "height": 5,
        },
        {
            "building_id": "BUILDING_DUPLICATE",
            "plot_id": "PLOT_001",
            "boundary": [[5, 5], [7, 5], [7, 7], [5, 7], [5, 5]],
            "height": 8,
        },
    ]

    with pytest.raises(ValueError, match="mesh names must be unique"):
        load_layout_data(_write_layout(tmp_path, _building_layout(buildings)))


@pytest.mark.parametrize(
    ("building_id", "plots", "roads"),
    [
        (
            "PLOT_001",
            None,
            [],
        ),
        (
            "ROAD_NETWORK_ROAD_001_1",
            [
                {
                    "plot_id": "PLOT_001",
                    "boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
                }
            ],
            [
                {
                    "road_id": "ROAD_001",
                    "boundary": [[12, 0], [14, 0], [14, 10], [12, 10], [12, 0]],
                }
            ],
        ),
    ],
)
def test_building_name_collision_with_plot_or_road_is_rejected(
    tmp_path, building_id, plots, roads
):
    building = {
        "building_id": building_id,
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
        "height": 5,
    }
    input_file = _write_layout(
        tmp_path,
        _building_layout([building], plots=plots, roads=roads),
    )
    layout = load_layout_data(input_file)

    with pytest.raises(ValueError, match="Duplicate scene geometry name"):
        generate_3d_layout(layout)


def test_buildings_export_and_reload_with_names_coordinates_and_colors(tmp_path):
    sample_file = BASE_DIR / "samples" / "building_layout.json"
    layout = load_layout_data(sample_file)
    scene = generate_3d_layout(layout)
    output_file = tmp_path / "building_layout.glb"

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    for building_id in ("BUILDING_001", "BUILDING_002"):
        assert building_id in loaded_scene.geometry
        assert loaded_scene.geometry[building_id].bounds[0] == pytest.approx(
            scene.geometry[building_id].bounds[0]
        )
        assert loaded_scene.geometry[building_id].bounds[1] == pytest.approx(
            scene.geometry[building_id].bounds[1]
        )
    first_colors = set(
        map(
            tuple,
            loaded_scene.geometry["BUILDING_001"].visual.face_colors.tolist(),
        )
    )
    second_colors = set(
        map(
            tuple,
            loaded_scene.geometry["BUILDING_002"].visual.face_colors.tolist(),
        )
    )
    assert first_colors != second_colors
def test_optimization_metadata_is_preserved_in_scene():
    layout_data = {
        "land_boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        "plots": [],
        "roads": [],
        "setbacks": {},
        "buildable_polygon": None,
        "requested_plot_width": 3.0,
        "requested_plot_length": 4.0,
        "selected_plot_width": 4.0,
        "selected_plot_length": 3.0,
        "selected_orientation": "rotated",
        "optimization_metrics": {
            "normal_plot_count": 3,
            "rotated_plot_count": 4,
        },
        "selection_scope": "normal_or_90_degree_rotation",
    }

    scene = generate_3d_layout(layout_data)

    assert scene.metadata["optimization"]["requested_plot_width"] == 3.0
    assert scene.metadata["optimization"]["requested_plot_length"] == 4.0
    assert scene.metadata["optimization"]["selected_plot_width"] == 4.0
    assert scene.metadata["optimization"]["selected_plot_length"] == 3.0
    assert scene.metadata["optimization"]["selected_orientation"] == "rotated"
    assert scene.metadata["optimization"]["optimization_metrics"]["rotated_plot_count"] == 4
    assert scene.metadata["optimization"]["selection_scope"] == "normal_or_90_degree_rotation"


def test_optional_building_roof_preserves_footprint_and_pbr_metadata():
    from shapely.geometry import Polygon
    building = {
        "building_id": "ROOF_BUILDING",
        "plot_id": "PLOT_001",
        "polygon": Polygon([(2, 2), (8, 2), (8, 8), (2, 8)]),
        "height": 4.0,
        "base_elevation": 0.5,
        "roof_type": "gabled",
        "roof_height": 0.6,
        "color": [175, 85, 65, 255],
    }

    mesh = create_building_mesh(building)

    assert mesh.bounds[0, :2] == pytest.approx([2, 2])
    assert mesh.bounds[1, 2] == pytest.approx(5.1)
    assert mesh.metadata["pbr_metallic"] == 0.08