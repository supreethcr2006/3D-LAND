
import json
import struct
from pathlib import Path

import numpy as np
import pytest
import trimesh

from plot_generator import (
    load_layout_data,
    generate_3d_layout,
    get_scene_inspection_views,
    export_layout,
    create_road_network,
    create_plot_boundary,
    optimize_mesh,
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


def _write_test_texture(tmp_path, relative_path="textures/test.png"):
    from PIL import Image

    texture_file = tmp_path / relative_path
    texture_file.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (4, 4), (210, 135, 85)).save(texture_file)
    return texture_file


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


def _terrain_layout(land_boundary, elevation_points):
    return {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": land_boundary,
        "plots": [],
        "roads": [],
        "buildings": [],
        "terrain": {"elevation_points": elevation_points},
    }


def _glb_y_up_bounds(bounds):
    rotation = trimesh.transformations.rotation_matrix(
        -np.pi / 2, [1, 0, 0]
    )
    transformed = trimesh.transform_points(
        trimesh.bounds.corners(bounds), rotation
    )
    return np.vstack((transformed.min(axis=0), transformed.max(axis=0)))


def _scene_geometry_bounds(scene, name):
    transform, geometry_name = scene.graph.get(name)
    vertices = trimesh.transform_points(
        scene.geometry[geometry_name].vertices, transform
    )
    return np.vstack((vertices.min(axis=0), vertices.max(axis=0)))


def _glb_mesh_colors(glb_file, mesh_name):
    glb_bytes = glb_file.read_bytes()
    json_length, _ = struct.unpack_from("<I4s", glb_bytes, 12)
    json_start = 20
    json_end = json_start + json_length
    gltf = json.loads(glb_bytes[json_start:json_end].decode("utf-8").rstrip())
    mesh = next(mesh for mesh in gltf["meshes"] if mesh.get("name") == mesh_name)
    color_accessor_index = mesh["primitives"][0]["attributes"]["COLOR_0"]
    color_accessor = gltf["accessors"][color_accessor_index]
    buffer_view = gltf["bufferViews"][color_accessor["bufferView"]]
    bin_length = struct.unpack_from("<I", glb_bytes, json_end)[0]
    bin_start = json_end + 8
    data_start = (
        bin_start
        + buffer_view.get("byteOffset", 0)
        + color_accessor.get("byteOffset", 0)
    )
    component_formats = {5121: "B", 5123: "H", 5125: "I", 5126: "f"}
    component_format = component_formats[color_accessor["componentType"]]
    component_size = struct.calcsize(component_format)
    component_count = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[
        color_accessor["type"]
    ]
    element_size = component_size * component_count
    stride = buffer_view.get("byteStride", element_size)
    colors = []
    for index in range(color_accessor["count"]):
        offset = data_start + index * stride
        values = struct.unpack_from(
            "<" + component_format * component_count, glb_bytes, offset
        )
        colors.append(tuple(values))
    assert data_start + (color_accessor["count"] - 1) * stride + element_size <= (
        bin_start + bin_length
    )
    return set(colors)


def _glb_mesh_color_range(glb_file, mesh_name):
    colors = _glb_mesh_colors(glb_file, mesh_name)
    return (
        [min(color[channel] for color in colors) for channel in range(4)],
        [max(color[channel] for color in colors) for channel in range(4)],
    )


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

    glb_bytes = output_file.read_bytes()
    json_length, _ = struct.unpack_from("<I4s", glb_bytes, 12)
    gltf = json.loads(
        glb_bytes[20 : 20 + json_length].decode("utf-8").rstrip()
    )
    primitives = [
        primitive
        for mesh in gltf["meshes"]
        for primitive in mesh.get("primitives", [])
    ]
    assert primitives
    for primitive in primitives:
        attributes = primitive["attributes"]
        assert "NORMAL" in attributes
        assert (
            gltf["accessors"][attributes["NORMAL"]]["count"]
            == gltf["accessors"][attributes["POSITION"]]["count"]
        )


def test_export_glb_preserves_all_object_bounds_without_mutating_scene(
    tmp_path,
):
    layout = load_layout_data(BASE_DIR / "samples" / "large_multi_plot_layout.json")
    scene = generate_3d_layout(layout)
    original_bounds = {
        name: mesh.bounds.copy() for name, mesh in scene.geometry.items()
    }
    original_vertices = {
        name: mesh.vertices.copy() for name, mesh in scene.geometry.items()
    }
    output_file = tmp_path / "roundtrip" / "large_layout.glb"

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    assert set(loaded_scene.geometry) == set(scene.geometry)
    assert len(loaded_scene.geometry) == len(scene.geometry)
    for name in scene.geometry:
        np.testing.assert_allclose(
            _scene_geometry_bounds(loaded_scene, name),
            _glb_y_up_bounds(original_bounds[name]),
            rtol=1e-6, atol=1e-5,
        )
        np.testing.assert_array_equal(
            scene.geometry[name].vertices, original_vertices[name]
        )


def test_export_glb_invalid_output_parent_reports_path_and_preserves_file(
    tmp_path,
):
    scene = generate_3d_layout(load_layout_data(SAMPLE_FILE))
    blocked_parent = tmp_path / "occupied"
    blocked_parent.write_text("preserve this file", encoding="utf-8")
    output_file = blocked_parent / "layout.glb"

    with pytest.raises(OSError, match="Cannot prepare GLB output path"):
        export_layout(scene, output_file)

    assert blocked_parent.read_text(encoding="utf-8") == "preserve this file"
    assert not output_file.exists()


def test_export_glb_rejects_non_scene_input(tmp_path):
    with pytest.raises(TypeError, match="requires a Trimesh Scene"):
        export_layout(trimesh.Trimesh(), tmp_path / "invalid.glb")


def test_export_glb_failure_preserves_existing_destination_and_cleans_stage(
    tmp_path, monkeypatch
):
    import plot_generator

    scene = generate_3d_layout(load_layout_data(SAMPLE_FILE))
    output_file = tmp_path / "existing.glb"
    original_bytes = b"existing output must remain intact"
    output_file.write_bytes(original_bytes)

    def fail_material_injection(*args, **kwargs):
        raise ValueError("injected PBR failure")

    monkeypatch.setattr(
        plot_generator, "add_glb_pbr_material", fail_material_injection
    )
    with pytest.raises(RuntimeError, match="injected PBR failure"):
        export_layout(scene, output_file)

    assert output_file.read_bytes() == original_bytes
    assert list(tmp_path.glob(".existing.*.glb")) == []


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

    plot = _scene_geometry_bounds(loaded_scene, "PLOT_001")

    assert plot == pytest.approx(
        _glb_y_up_bounds(scene.geometry["PLOT_001"].bounds)
    )


def test_glb_preserves_multiple_face_colors(tmp_path):
    layout = load_layout_data(SAMPLE_FILE)
    scene = generate_3d_layout(layout)

    output_file = tmp_path / "material_test.glb"
    export_layout(scene, output_file)

    loaded_scene = trimesh.load(output_file)

    assert len(_glb_mesh_colors(output_file, "PLOT_001")) > 1
    assert len(
        _glb_mesh_colors(
            output_file, "ROAD_NETWORK_ROAD_001_ROAD_002_1"
        )
    ) > 1


def test_default_render_materials_are_applied_to_scene_categories():
    layout = load_layout_data(BASE_DIR / "samples" / "backend_land.json")
    scene = generate_3d_layout(layout)

    road_name = next(
        name
        for name, mesh in scene.geometry.items()
        if mesh.metadata.get("material_type") == "asphalt"
    )
    assert scene.geometry["LAND_BASE"].metadata["material_category"] == "land"
    assert scene.geometry["PLOT_001"].metadata["material_category"] == "plot"
    assert scene.geometry[road_name].metadata["material_category"] == "road"
    assert layout["render_materials"] == {}


def test_custom_render_materials_override_colors_and_validate_pbr_values(
    tmp_path,
):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        "plots": [
            {
                "plot_id": "PLOT_MATERIAL",
                "boundary": [[1, 1], [6, 1], [6, 6], [1, 6], [1, 1]],
            }
        ],
        "roads": [],
        "render_materials": {
            "plot": {
                "color": [12, 34, 56],
                "roughness": 0.35,
                "metallic": 0.2,
            }
        },
    }

    loaded_layout = load_layout_data(_write_layout(tmp_path, layout))
    scene = generate_3d_layout(loaded_layout)
    plot = scene.geometry["PLOT_MATERIAL"]

    assert set(map(tuple, plot.visual.face_colors)) == {(12, 34, 56, 255)}
    assert scene.metadata["render_materials"]["plot"] == {
        "color": [12, 34, 56, 255],
        "roughness": 0.35,
        "metallic": 0.2,
    }


@pytest.mark.parametrize(
    ("material_settings", "error_message"),
    [
        ({"plot": {"roughness": -0.1}}, "roughness"),
        ({"road": {"roughness": 1.1}}, "roughness"),
        ({"roof": {"roughness": True}}, "roughness"),
        ({"building": {"metallic": float("inf")}}, "metallic"),
        ({"terrain": {"color": [1, 2, 300]}}, "color"),
        ({"unknown": {"roughness": 0.5}}, "Unsupported render material"),
        ({"road": {"wrap": True}}, "Unsupported render material"),
    ],
)
def test_invalid_render_material_configuration_is_rejected(
    tmp_path, material_settings, error_message
):
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        [[0, 0, 1], [10, 0, 1], [10, 10, 1]],
    )
    layout.pop("terrain")
    layout["render_materials"] = material_settings

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(_write_layout(tmp_path, layout))


def test_textures_generate_uvs_and_survive_glb_export(tmp_path):
    pytest.importorskip("PIL.Image")
    texture_file = _write_test_texture(tmp_path)
    layout = _building_layout(
        [
            {
                "building_id": "BUILDING_TEXTURE",
                "plot_id": "PLOT_001",
                "boundary": [[2, 2], [5, 2], [5, 5], [2, 5], [2, 2]],
                "floor_count": 2,
                "floor_height": 2.5,
                "roof_type": "gable",
            }
        ]
    )
    layout["roads"] = [
        {
            "road_id": "ROAD_TEXTURE",
            "boundary": [[12, 1], [14, 1], [14, 4], [12, 4], [12, 1]],
        }
    ]
    layout["parks"] = [
        {
            "area_id": "PARK_TEXTURE",
            "boundary": [[15, 1], [19, 1], [19, 5], [15, 5], [15, 1]],
        }
    ]
    layout["render_materials"] = {
        category: {"texture": "textures/test.png", "uv_scale": [0.5, 0.75]}
        for category in (
            "land",
            "plot",
            "road",
            "building",
            "roof",
            "floor_slab",
            "shared_area",
        )
    }

    loaded_layout = load_layout_data(_write_layout(tmp_path, layout))
    scene = generate_3d_layout(loaded_layout)
    assert Path(scene.metadata["render_materials"]["plot"]["texture"]) == (
        texture_file.resolve()
    )
    assert scene.geometry["PLOT_001"].is_watertight
    assert scene.geometry["PLOT_001"].visual.kind == "texture"
    assert scene.geometry["PLOT_001"].visual.uv.shape == (
        len(scene.geometry["PLOT_001"].vertices),
        2,
    )

    output_file = tmp_path / "textured_layout.glb"
    export_layout(scene, output_file)
    glb_bytes = output_file.read_bytes()
    json_length, _ = struct.unpack_from("<I4s", glb_bytes, 12)
    gltf = json.loads(glb_bytes[20 : 20 + json_length].decode().rstrip())
    assert gltf["images"]
    assert all(
        "bufferView" in image and "uri" not in image
        for image in gltf["images"]
    )
    category_materials = {
        material["extras"]["materialCategory"]: material
        for material in gltf["materials"]
        if material.get("name", "").startswith("LANDGEN_PBR_")
    }
    for category in layout["render_materials"]:
        assert "baseColorTexture" in category_materials[category][
            "pbrMetallicRoughness"
        ]

    reloaded = trimesh.load(output_file, force="scene")
    textured_plot = reloaded.geometry["PLOT_001"]
    assert textured_plot.visual.kind == "texture"
    assert textured_plot.visual.uv.shape == (
        len(textured_plot.vertices),
        2,
    )
    assert textured_plot.visual.material.baseColorTexture is not None
    assert textured_plot.is_watertight

    meshes = {mesh["name"]: mesh for mesh in gltf["meshes"]}
    plot_inspection = meshes["PLOT_001"]["extras"]["landgenInspection"]
    assert plot_inspection["kind"] == "plot"
    assert plot_inspection["id"] == "PLOT_001"
    assert plot_inspection["area_m2"] == pytest.approx(100)
    building_inspection = meshes["BUILDING_TEXTURE"]["extras"][
        "landgenInspection"
    ]
    assert building_inspection["kind"] == "building"
    assert building_inspection["plot_id"] == "PLOT_001"
    assert building_inspection["floor_count"] == 2
    assert building_inspection["floor_height_m"] == pytest.approx(2.5)
    road_inspection = next(
        mesh["extras"]["landgenInspection"]
        for mesh in gltf["meshes"]
        if mesh["extras"].get("material_type") == "asphalt"
    )
    assert road_inspection["ids"] == ["ROAD_TEXTURE"]
    area_inspection = meshes["PARK_TEXTURE"]["extras"]["landgenInspection"]
    assert area_inspection["kind"] == "shared_area"
    assert area_inspection["id"] == "PARK_TEXTURE"


def test_terrain_texture_uv_and_glb_embedding(tmp_path):
    pytest.importorskip("PIL.Image")
    _write_test_texture(tmp_path)
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        [[0, 0, 0], [10, 0, 0], [10, 10, 0], [0, 10, 0], [5, 5, 1]],
    )
    layout["render_materials"] = {
        "terrain": {"texture": "textures/test.png"}
    }

    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )
    terrain = scene.geometry["LAND_TERRAIN"]
    assert terrain.visual.kind == "texture"
    assert terrain.visual.uv.shape == (len(terrain.vertices), 2)

    output_file = tmp_path / "textured_terrain.glb"
    export_layout(scene, output_file)
    reloaded = trimesh.load(output_file, force="scene")
    assert (
        reloaded.geometry["LAND_TERRAIN"]
        .visual.material.baseColorTexture
        is not None
    )


@pytest.mark.parametrize(
    ("texture_value", "uv_scale", "error_message"),
    [
        ("missing.png", None, "does not exist"),
        ("textures/test.png", 0, "uv_scale"),
        ("textures/test.png", [1, float("nan")], "uv_scale"),
    ],
)
def test_invalid_texture_paths_and_uv_scales_are_rejected(
    tmp_path, texture_value, uv_scale, error_message
):
    if texture_value == "textures/test.png":
        _write_test_texture(tmp_path)
    settings = {"texture": texture_value}
    if uv_scale is not None:
        settings["uv_scale"] = uv_scale
    layout = _building_layout([])
    layout["render_materials"] = {"building": settings}

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(_write_layout(tmp_path, layout))


def test_unsupported_and_corrupt_texture_images_are_rejected(tmp_path):
    unsupported = tmp_path / "textures" / "unsupported.bmp"
    unsupported.parent.mkdir(parents=True, exist_ok=True)
    unsupported.write_bytes(b"not an image")
    layout = _building_layout([])
    layout["render_materials"] = {
        "building": {"texture": "textures/unsupported.bmp"}
    }
    with pytest.raises(ValueError, match="Unsupported texture format"):
        load_layout_data(_write_layout(tmp_path, layout))

    corrupt = tmp_path / "textures" / "corrupt.png"
    corrupt.write_bytes(b"invalid png data")
    layout["render_materials"]["building"]["texture"] = "textures/corrupt.png"
    with pytest.raises(ValueError, match="Invalid texture image"):
        load_layout_data(_write_layout(tmp_path, layout))


def test_glb_preserves_pbr_materials_and_colors_for_all_scene_categories(
    tmp_path,
):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [20, 0], [20, 20], [0, 20], [0, 0]],
        "plots": [
            {
                "plot_id": "PLOT_PBR",
                "boundary": [[1, 1], [7, 1], [7, 7], [1, 7], [1, 1]],
            }
        ],
        "roads": [
            {
                "road_id": "ROAD_PBR",
                "boundary": [[9, 1], [12, 1], [12, 4], [9, 4], [9, 1]],
            }
        ],
        "parks": [
            {
                "area_id": "PARK_PBR",
                "boundary": [[14, 1], [18, 1], [18, 5], [14, 5], [14, 1]],
            }
        ],
        "buildings": [
            {
                "building_id": "BUILDING_PBR",
                "plot_id": "PLOT_PBR",
                "boundary": [[2, 2], [5, 2], [5, 5], [2, 5], [2, 2]],
                "floor_count": 2,
                "floor_height": 2,
                "roof_type": "gable",
            }
        ],
        "render_materials": {
            "land": {"roughness": 0.95, "metallic": 0.0},
            "plot": {
                "color": [30, 120, 45, 255],
                "roughness": 0.8,
                "metallic": 0.05,
            },
            "road": {
                "color": [50, 55, 60, 255],
                "roughness": 0.9,
                "metallic": 0.0,
            },
            "building": {
                "color": [180, 90, 60, 255],
                "roughness": 0.7,
                "metallic": 0.0,
            },
            "roof": {
                "color": [110, 70, 50, 255],
                "roughness": 0.65,
                "metallic": 0.05,
            },
            "floor_slab": {
                "color": [130, 130, 135, 255],
                "roughness": 0.85,
                "metallic": 0.0,
            },
            "shared_area": {
                "color": [40, 160, 70, 255],
                "roughness": 0.95,
                "metallic": 0.0,
            },
            "terrain": {
                "color": [90, 155, 80, 255],
                "roughness": 1.0,
                "metallic": 0.0,
            },
        },
    }
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )
    category_to_name = {
        mesh.metadata["material_category"]: name
        for name, mesh in scene.geometry.items()
        if "material_category" in mesh.metadata
    }
    expected_categories = {
        "land",
        "plot",
        "road",
        "building",
        "roof",
        "floor_slab",
        "shared_area",
    }
    assert expected_categories <= set(category_to_name)

    output_file = tmp_path / "pbr_categories.glb"
    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    glb_bytes = output_file.read_bytes()
    json_length = struct.unpack_from("<I", glb_bytes, 12)[0]
    gltf = json.loads(glb_bytes[20 : 20 + json_length].decode("utf-8").rstrip())
    materials_by_category = {
        material["extras"]["materialCategory"]: material
        for material in gltf["materials"]
        if material.get("extras", {}).get("materialCategory")
    }
    assert expected_categories <= set(materials_by_category)

    for category, geometry_name in category_to_name.items():
        material = materials_by_category[category]
        pbr = material["pbrMetallicRoughness"]
        assert pbr["roughnessFactor"] == pytest.approx(
            layout["render_materials"][category]["roughness"]
        )
        assert pbr["metallicFactor"] == pytest.approx(
            layout["render_materials"][category]["metallic"]
        )
        loaded_mesh = loaded_scene.geometry[geometry_name]
        configured_color = layout["render_materials"][category].get("color")
        if configured_color is not None:
            color_min, color_max = _glb_mesh_color_range(
                output_file, geometry_name
            )
            assert color_min == configured_color
            assert color_max == configured_color
            assert loaded_mesh.visual.kind == "texture"
        assert _scene_geometry_bounds(loaded_scene, geometry_name) == pytest.approx(
            _glb_y_up_bounds(scene.geometry[geometry_name].bounds)
        )


def test_terrain_pbr_material_and_color_survive_glb_export(tmp_path):
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        [[0, 0, 0], [10, 0, 1], [10, 10, 2], [0, 10, 1]],
    )
    layout["render_materials"] = {
        "terrain": {
            "color": [75, 135, 85, 255],
            "roughness": 0.96,
            "metallic": 0.0,
        }
    }
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )
    output_file = tmp_path / "terrain_pbr.glb"

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")
    glb_bytes = output_file.read_bytes()
    json_length = struct.unpack_from("<I", glb_bytes, 12)[0]
    gltf = json.loads(glb_bytes[20 : 20 + json_length].decode("utf-8").rstrip())
    terrain_material = next(
        material
        for material in gltf["materials"]
        if material.get("extras", {}).get("materialCategory") == "terrain"
    )

    assert "LAND_TERRAIN" in loaded_scene.geometry
    assert terrain_material["pbrMetallicRoughness"]["roughnessFactor"] == (
        pytest.approx(0.96)
    )
    assert _glb_mesh_color_range(output_file, "LAND_TERRAIN") == (
        [75, 135, 85, 255],
        [75, 135, 85, 255],
    )
    assert loaded_scene.geometry["LAND_TERRAIN"].visual.kind == "texture"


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


def test_centerline_roads_use_configured_width_elevation_and_height(tmp_path):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [12, 0], [12, 12], [0, 12], [0, 0]],
        "plots": [],
        "roads": [
            {
                "road_id": "ROAD_HORIZONTAL",
                "centerline": [[1, 3], [11, 3]],
                "width": 2,
                "height": 0.2,
                "elevation": 1.5,
            },
            {
                "road_id": "ROAD_VERTICAL",
                "centerline": [[6, 1], [6, 11]],
                "width": 3,
                "height": 0.3,
                "elevation": 1.5,
            },
        ],
    }

    parsed_layout = load_layout_data(_write_layout(tmp_path, layout))
    road_networks = create_road_network(parsed_layout["roads"])

    assert len(road_networks) == 1
    road = road_networks[0]
    assert road["name"] == "ROAD_NETWORK_ROAD_HORIZONTAL_ROAD_VERTICAL_1"
    assert road["mesh"].is_watertight
    assert road["mesh"].metadata["road_ids"] == [
        "ROAD_HORIZONTAL",
        "ROAD_VERTICAL",
    ]
    assert road["mesh"].metadata["height"] == pytest.approx(0.3)
    assert road["mesh"].metadata["elevation"] == pytest.approx(1.5)
    assert road["mesh"].bounds[0][2] == pytest.approx(1.5)
    assert road["mesh"].bounds[1][2] == pytest.approx(1.8)
    assert parsed_layout["roads"][0]["polygon"].bounds == pytest.approx(
        (0, 2, 12, 4)
    )
    assert parsed_layout["roads"][1]["polygon"].bounds == pytest.approx(
        (4.5, -0.5, 7.5, 12.5)
    )


def test_roads_at_different_elevations_remain_separate_networks():
    from shapely.geometry import box

    road_networks = create_road_network(
        [
            {
                "road_id": "ROAD_LOW",
                "height": 0.1,
                "elevation": 0,
                "polygon": box(0, 0, 5, 2),
            },
            {
                "road_id": "ROAD_HIGH",
                "height": 0.2,
                "elevation": 0.5,
                "polygon": box(2, 0, 7, 2),
            },
        ]
    )

    assert len(road_networks) == 2
    assert road_networks[0]["mesh"].bounds[0][2] == pytest.approx(0)
    assert road_networks[0]["mesh"].bounds[1][2] == pytest.approx(0.1)
    assert road_networks[1]["mesh"].bounds[0][2] == pytest.approx(0.5)
    assert road_networks[1]["mesh"].bounds[1][2] == pytest.approx(0.7)


def test_centerline_road_follows_irregular_terrain_and_exports(tmp_path):
    land_boundary = [
        [0, 0],
        [10, 0],
        [10, 4],
        [6, 4],
        [6, 10],
        [0, 10],
        [0, 0],
    ]
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": land_boundary,
        "plots": [],
        "roads": [
            {
                "road_id": "ROAD_ON_TERRAIN",
                "centerline": [[1, 2], [5, 2]],
                "width": 1,
                "height": 0.2,
                "elevation": 0.3,
            }
        ],
        "terrain": {
            "elevation_points": [
                [0, 0, 0],
                [10, 0, 1],
                [10, 4, 1.4],
                [6, 4, 1.0],
                [6, 10, 1.6],
                [0, 10, 1],
                [2, 2, 0.6],
                [5, 2, 0.9],
            ]
        },
    }

    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )
    road_name = next(
        name
        for name, mesh in scene.geometry.items()
        if mesh.metadata.get("material_type") == "asphalt"
    )
    road = scene.geometry[road_name]
    output_file = tmp_path / "terrain_road.glb"

    assert road.is_watertight
    assert road.bounds[0][2] > 0.3
    assert road.bounds[1][2] > road.bounds[0][2]
    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")
    assert road_name in loaded_scene.geometry
    assert _scene_geometry_bounds(loaded_scene, road_name) == pytest.approx(
        _glb_y_up_bounds(road.bounds)
    )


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


def test_backend_common_area_id_is_preserved_in_scene(tmp_path):
    layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        "plots": [],
        "common_areas": [
            {
                "common_area_id": "PARK_001",
                "type": "park",
                "boundary": [[1, 1], [4, 1], [4, 4], [1, 4], [1, 1]],
            }
        ],
    }
    layout_file = _write_layout(tmp_path, layout)
    parsed_layout = load_layout_data(layout_file)
    scene = generate_3d_layout(parsed_layout)

    assert parsed_layout["shared_areas"][0]["mesh_name"] == "PARK_001"
    assert "PARK_001" in scene.geometry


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
    assert _scene_geometry_bounds(loaded_scene, "PARK_001") == pytest.approx(
        _glb_y_up_bounds(scene.geometry["PARK_001"].bounds)
    )
    assert _scene_geometry_bounds(loaded_scene, "COMMON_AREA_001") == pytest.approx(
        _glb_y_up_bounds(scene.geometry["COMMON_AREA_001"].bounds)
    )
    park_colors = _glb_mesh_colors(output_file, "PARK_001")
    common_area_colors = _glb_mesh_colors(
        output_file, "COMMON_AREA_001"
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
    assert _scene_geometry_bounds(loaded_scene, "PARK_MULTIPART") == pytest.approx(
        _glb_y_up_bounds(park.bounds)
    )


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
    assert building.metadata["height"] == 4.0
    assert not any(
        name.startswith("BUILDING_001_FLOOR_") for name in scene.geometry
    )


def test_multifloor_building_has_connected_visible_floor_divisions(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_FLOORS",
                "plot_id": "PLOT_001",
                "boundary": [[2, 2], [4, 2], [4, 5], [2, 5], [2, 2]],
                "floor_count": 3,
                "floor_height": 2.0,
                "base_elevation": 0.5,
                "color": [0, 0, 0, 255],
            }
        ]
    )
    layout = load_layout_data(_write_layout(tmp_path, layout_data))
    scene = generate_3d_layout(layout)
    building = scene.geometry["BUILDING_FLOORS"]

    assert building.is_watertight
    assert building.bounds[0] == pytest.approx([2, 2, 0.5])
    assert building.bounds[1] == pytest.approx([4, 5, 6.5])
    assert building.metadata["floor_count"] == 3
    assert building.metadata["floor_height"] == 2.0
    assert {round(float(z), 6) for z in building.vertices[:, 2]} == {
        0.5,
        2.5,
        4.5,
        6.5,
    }
    side_colors = {
        tuple(color)
        for color, normal in zip(
            building.visual.face_colors, building.face_normals
        )
        if abs(normal[2]) <= 0.5
    }
    assert len(side_colors) == 2

    slab_names = [
        "BUILDING_FLOORS_FLOOR_02_SLAB",
        "BUILDING_FLOORS_FLOOR_03_SLAB",
    ]
    slabs = [scene.geometry[name] for name in slab_names]
    assert all(slab.is_watertight for slab in slabs)
    assert [slab.metadata["floor_number"] for slab in slabs] == [2, 3]
    for slab, top_elevation in zip(slabs, [2.5, 4.5]):
        assert slab.metadata["material_type"] == "building_floor_slab"
        assert slab.metadata["building_id"] == "BUILDING_FLOORS"
        assert slab.bounds[0][:2] == pytest.approx([2.01, 2.01])
        assert slab.bounds[1][:2] == pytest.approx([3.99, 4.99])
        assert slab.bounds[1][2] == pytest.approx(top_elevation)
        assert slab.bounds[1][2] - slab.bounds[0][2] == pytest.approx(0.12)
        assert set(map(tuple, slab.visual.face_colors)) == {
            (145, 150, 155, 255)
        }
    assert slabs[0].bounds[1][2] < slabs[1].bounds[0][2]


def test_buildings_support_different_floor_counts_and_inferred_dimensions(tmp_path):
    buildings = [
        {
            "building_id": "BUILDING_TWO_FLOORS",
            "plot_id": "PLOT_001",
            "boundary": [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]],
            "floor_count": 2,
            "height": 6,
        },
        {
            "building_id": "BUILDING_THREE_FLOORS",
            "plot_id": "PLOT_001",
            "boundary": [[5, 5], [8, 5], [8, 8], [5, 8], [5, 5]],
            "floor_height": 1.5,
            "height": 4.5,
        },
    ]
    layout = load_layout_data(
        _write_layout(tmp_path, _building_layout(buildings))
    )
    scene = generate_3d_layout(layout)

    first = scene.geometry["BUILDING_TWO_FLOORS"]
    second = scene.geometry["BUILDING_THREE_FLOORS"]
    assert first.metadata["floor_count"] == 2
    assert first.metadata["floor_height"] == 3
    assert first.bounds[1][2] - first.bounds[0][2] == pytest.approx(6)
    assert len(
        [
            name
            for name in scene.geometry
            if name.startswith("BUILDING_TWO_FLOORS_FLOOR_")
        ]
    ) == 1
    assert second.metadata["floor_count"] == 3
    assert second.metadata["floor_height"] == 1.5
    assert second.bounds[1][2] - second.bounds[0][2] == pytest.approx(4.5)
    assert len(
        [
            name
            for name in scene.geometry
            if name.startswith("BUILDING_THREE_FLOORS_FLOOR_")
        ]
    ) == 2


@pytest.mark.parametrize(
    ("floor_fields", "error_message"),
    [
        ({"floor_count": 0, "floor_height": 2}, "floor_count"),
        ({"floor_count": -1, "floor_height": 2}, "floor_count"),
        ({"floor_count": True, "floor_height": 2}, "floor_count"),
        ({"floor_count": 1.5, "floor_height": 2}, "floor_count"),
        ({"floor_count": float("inf"), "floor_height": 2}, "floor_count"),
        ({"floor_count": float("nan"), "floor_height": 2}, "floor_count"),
        ({"floor_count": 2, "floor_height": 0}, "floor_height"),
        ({"floor_count": 2, "floor_height": -1}, "floor_height"),
        ({"floor_count": 2, "floor_height": True}, "floor_height"),
        ({"floor_count": 2, "floor_height": float("inf")}, "floor_height"),
        ({"floor_count": 2, "floor_height": float("nan")}, "floor_height"),
        (
            {"floor_count": 2, "floor_height": 2, "height": 5},
            "height must equal",
        ),
    ],
)
def test_invalid_building_floor_values_are_rejected(
    tmp_path, floor_fields, error_message
):
    building = {
        "building_id": "BUILDING_INVALID_FLOORS",
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
        **floor_fields,
    }

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(_write_layout(tmp_path, _building_layout([building])))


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
    assert scene.geometry["BUILDING_001_ROOF"].metadata["roof_type"] == "flat"
    assert scene.geometry["BUILDING_002_ROOF"].metadata["roof_type"] == "flat"


def test_roof_types_follow_footprints_and_building_heights(tmp_path):
    buildings = [
        {
            "building_id": "BUILDING_FLAT",
            "plot_id": "PLOT_001",
            "boundary": [[1, 1], [4, 1], [4, 4], [1, 4], [1, 1]],
            "height": 3,
            "roof_type": "flat",
            "roof_height": 0.2,
            "roof_color": [125, 100, 75, 255],
        },
        {
            "building_id": "BUILDING_GABLE",
            "plot_id": "PLOT_001",
            "boundary": [[5, 1], [9, 1], [9, 4], [5, 4], [5, 1]],
            "height": 4,
            "roof_type": "gable",
            "roof_height": 1.2,
            "roof_color": [145, 75, 55, 255],
        },
        {
            "building_id": "BUILDING_HIP",
            "plot_id": "PLOT_001",
            "boundary": [[1, 5], [5, 5], [5, 9], [1, 9], [1, 5]],
            "height": 5,
            "roof_type": "hip",
            "roof_height": 0.8,
            "roof_color": [80, 110, 150, 255],
        },
    ]
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, _building_layout(buildings)))
    )
    expected = [
        ("BUILDING_FLAT", "flat", 3, 0.2, 9),
        ("BUILDING_GABLE", "gable", 4, 1.2, 12),
        ("BUILDING_HIP", "hip", 5, 0.8, 16),
    ]

    for building_id, roof_type, wall_height, roof_height, footprint_area in expected:
        roof_name = f"{building_id}_ROOF"
        roof = scene.geometry[roof_name]
        building = scene.geometry[building_id]

        assert roof.metadata["roof_type"] == roof_type
        assert roof.metadata["building_id"] == building_id
        assert roof.bounds[0][:2] == pytest.approx(building.bounds[0][:2])
        assert roof.bounds[1][:2] == pytest.approx(building.bounds[1][:2])
        assert roof.bounds[0][2] == pytest.approx(
            building.bounds[0][2] + wall_height
        )
        assert roof.bounds[1][2] == pytest.approx(
            building.bounds[0][2] + wall_height + roof_height
        )
        projected_roof_area = sum(
            abs(
                (triangle[1][0] - triangle[0][0])
                * (triangle[2][1] - triangle[0][1])
                - (triangle[1][1] - triangle[0][1])
                * (triangle[2][0] - triangle[0][0])
            )
            / 2
            for triangle, normal in zip(roof.triangles, roof.face_normals)
            if normal[2] > 1e-8
        )
        assert projected_roof_area == pytest.approx(footprint_area)
        assert len(
            {tuple(sorted(face)) for face in roof.faces}
        ) == len(roof.faces)
        assert all(normal[2] >= -1e-8 for normal in roof.face_normals)


def test_roof_generation_supports_irregular_convex_footprints(tmp_path):
    from shapely.geometry import Polygon

    boundary = [
        [1, 1],
        [4, 0.5],
        [7, 1],
        [7, 4],
        [4, 4.5],
        [1, 4],
        [1, 1],
    ]
    footprint_area = Polygon(boundary).area
    building = {
        "building_id": "BUILDING_IRREGULAR_ROOF",
        "plot_id": "PLOT_001",
        "boundary": boundary,
        "height": 4,
        "roof_type": "gable",
        "roof_height": 1,
    }
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, _building_layout([building])))
    )
    roof = scene.geometry["BUILDING_IRREGULAR_ROOF_ROOF"]

    projected_roof_area = sum(
        abs(
            (triangle[1][0] - triangle[0][0])
            * (triangle[2][1] - triangle[0][1])
            - (triangle[1][1] - triangle[0][1])
            * (triangle[2][0] - triangle[0][0])
        )
        / 2
        for triangle, normal in zip(roof.triangles, roof.face_normals)
        if normal[2] > 1e-8
    )
    assert projected_roof_area == pytest.approx(footprint_area)
    assert roof.bounds[1][2] == pytest.approx(5.5)


def test_roof_names_colors_and_dimensions_survive_glb_export(tmp_path):
    building = {
        "building_id": "BUILDING_ROOF_GLB",
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [6, 2], [6, 5], [2, 5], [2, 2]],
        "height": 4,
        "roof_type": "hip",
        "roof_height": 1.25,
        "roof_color": [90, 110, 150, 255],
    }
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, _building_layout([building])))
    )
    roof_name = "BUILDING_ROOF_GLB_ROOF"
    roof = scene.geometry[roof_name]
    output_file = tmp_path / "roof_export.glb"

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    assert roof_name in loaded_scene.geometry
    loaded_roof = loaded_scene.geometry[roof_name]
    assert _scene_geometry_bounds(loaded_scene, roof_name) == pytest.approx(
        _glb_y_up_bounds(roof.bounds)
    )
    assert _glb_mesh_colors(output_file, roof_name) == {
        (90, 110, 150, 255)
    }
    assert loaded_roof.bounds[1][2] == pytest.approx(5.75)


@pytest.mark.parametrize(
    ("roof_fields", "error_message"),
    [
        ({"roof_type": "shed"}, "roof_type"),
        ({"roof_type": True}, "roof_type"),
        ({"roof_height": 0}, "roof_height"),
        ({"roof_height": -1}, "roof_height"),
        ({"roof_height": True}, "roof_height"),
        ({"roof_height": float("inf")}, "roof_height"),
        ({"roof_color": [1, 2]}, "roof color"),
    ],
)
def test_invalid_building_roof_configuration_is_rejected(
    tmp_path, roof_fields, error_message
):
    building = {
        "building_id": "BUILDING_INVALID_ROOF",
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
        "height": 4,
        **roof_fields,
    }

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(_write_layout(tmp_path, _building_layout([building])))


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


def test_building_fully_inside_buildable_area_is_accepted(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_BUILDABLE",
                "plot_id": "PLOT_001",
                "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
                "height": 4,
            }
        ]
    )
    layout_data["buildable_geometry"] = {
        "type": "Polygon",
        "coordinates": [[[1, 1], [9, 1], [9, 9], [1, 9], [1, 1]]],
    }

    layout = load_layout_data(_write_layout(tmp_path, layout_data))

    assert layout["buildings"][0]["building_id"] == "BUILDING_BUILDABLE"


def test_building_crossing_buildable_boundary_is_rejected(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_CROSSES_BUILDABLE",
                "plot_id": "PLOT_001",
                "boundary": [[4, 2], [6, 2], [6, 4], [4, 4], [4, 2]],
                "height": 4,
            }
        ]
    )
    layout_data["buildable_geometry"] = {
        "type": "Polygon",
        "coordinates": [[[1, 1], [5, 1], [5, 9], [1, 9], [1, 1]]],
    }

    with pytest.raises(
        ValueError,
        match="Building BUILDING_CROSSES_BUILDABLE extends outside the "
        "buildable area for assigned plot PLOT_001",
    ):
        load_layout_data(_write_layout(tmp_path, layout_data))


@pytest.mark.parametrize(
    ("setback_geometry", "building_boundary"),
    [
        (
            {
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[4, 4], [7, 4], [7, 7], [4, 7], [4, 4]]
                    ],
                }
            },
            [[3, 3], [5, 3], [5, 5], [3, 5], [3, 3]],
        ),
        (
            {
                "full_setback_zone_geometry": {
                    "type": "Polygon",
                    "coordinates": [
                        [[3, 3], [8, 3], [8, 8], [3, 8], [3, 3]],
                        [[4, 4], [4, 7], [7, 7], [7, 4], [4, 4]],
                    ],
                }
            },
            [[3.2, 3.2], [3.8, 3.2], [3.8, 3.8], [3.2, 3.8], [3.2, 3.2]],
        ),
    ],
)
def test_building_entering_setback_is_rejected(
    tmp_path, setback_geometry, building_boundary
):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_IN_SETBACK",
                "plot_id": "PLOT_001",
                "boundary": building_boundary,
                "height": 4,
            }
        ]
    )
    layout_data["setbacks"] = setback_geometry

    with pytest.raises(
        ValueError,
        match="Building BUILDING_IN_SETBACK intersects a prohibited setback area",
    ):
        load_layout_data(_write_layout(tmp_path, layout_data))


def test_building_inside_irregular_plot_is_accepted(tmp_path):
    plot = {
        "plot_id": "PLOT_IRREGULAR",
        "boundary": [
            [0, 0],
            [10, 0],
            [10, 4],
            [4, 4],
            [4, 10],
            [0, 10],
            [0, 0],
        ],
    }
    building = {
        "building_id": "BUILDING_IRREGULAR_PLOT",
        "plot_id": "PLOT_IRREGULAR",
        "boundary": [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]],
        "height": 4,
    }

    layout = load_layout_data(
        _write_layout(
            tmp_path,
            _building_layout([building], plots=[plot]),
        )
    )

    assert layout["buildings"][0]["building_id"] == "BUILDING_IRREGULAR_PLOT"


def test_multipolygon_buildable_area_contains_multipolygon_building(tmp_path):
    buildable_components = [
        [[[1, 1], [4, 1], [4, 9], [1, 9], [1, 1]]],
        [[[6, 1], [9, 1], [9, 9], [6, 9], [6, 1]]],
    ]
    building_geometry = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[2, 2], [3, 2], [3, 3], [2, 3], [2, 2]]],
            [[[7, 6], [8, 6], [8, 7], [7, 7], [7, 6]]],
        ],
    }
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_MULTIPOLYGON",
                "plot_id": "PLOT_001",
                "geometry": building_geometry,
                "height": 4,
            }
        ]
    )
    layout_data["buildable_geometry"] = {
        "type": "MultiPolygon",
        "coordinates": buildable_components,
    }

    layout = load_layout_data(_write_layout(tmp_path, layout_data))

    assert layout["buildings"][0]["polygon"].geom_type == "MultiPolygon"


def test_building_crossing_multipolygon_buildable_gap_is_rejected(tmp_path):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_IN_BUILDABLE_GAP",
                "plot_id": "PLOT_001",
                "boundary": [[3, 4], [7, 4], [7, 6], [3, 6], [3, 4]],
                "height": 4,
            }
        ]
    )
    layout_data["buildable_geometry"] = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[1, 1], [4, 1], [4, 9], [1, 9], [1, 1]]],
            [[[6, 1], [9, 1], [9, 9], [6, 9], [6, 1]]],
        ],
    }

    with pytest.raises(
        ValueError,
        match="Building BUILDING_IN_BUILDABLE_GAP extends outside the "
        "buildable area",
    ):
        load_layout_data(_write_layout(tmp_path, layout_data))


def test_buildings_without_optional_buildable_or_setback_geometry_are_accepted(
    tmp_path,
):
    building = {
        "building_id": "BUILDING_NO_OPTIONAL_GEOMETRY",
        "plot_id": "PLOT_001",
        "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
        "height": 4,
    }

    layout = load_layout_data(
        _write_layout(tmp_path, _building_layout([building]))
    )

    assert layout["buildings"][0]["building_id"] == (
        "BUILDING_NO_OPTIONAL_GEOMETRY"
    )


def test_buildings_use_buildable_area_for_their_assigned_plots(tmp_path):
    plots = [
        {
            "plot_id": "PLOT_LEFT",
            "boundary": [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        },
        {
            "plot_id": "PLOT_RIGHT",
            "boundary": [[10, 0], [20, 0], [20, 10], [10, 10], [10, 0]],
        },
    ]
    buildings = [
        {
            "building_id": "BUILDING_LEFT",
            "plot_id": "PLOT_LEFT",
            "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
            "height": 4,
        },
        {
            "building_id": "BUILDING_RIGHT",
            "plot_id": "PLOT_RIGHT",
            "boundary": [[12, 2], [14, 2], [14, 4], [12, 4], [12, 2]],
            "height": 4,
        },
    ]
    layout_data = _building_layout(buildings, plots=plots)
    layout_data["buildable_geometry"] = {
        "type": "MultiPolygon",
        "coordinates": [
            [[[1, 1], [9, 1], [9, 9], [1, 9], [1, 1]]],
            [[[11, 1], [19, 1], [19, 9], [11, 9], [11, 1]]],
        ],
    }

    layout = load_layout_data(_write_layout(tmp_path, layout_data))

    assert [building["plot_id"] for building in layout["buildings"]] == [
        "PLOT_LEFT",
        "PLOT_RIGHT",
    ]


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
        loaded_bounds = _scene_geometry_bounds(loaded_scene, building_id)
        expected_bounds = _glb_y_up_bounds(
            scene.geometry[building_id].bounds
        )
        assert loaded_bounds[0] == pytest.approx(
            expected_bounds[0]
        )
        assert loaded_bounds[1] == pytest.approx(
            expected_bounds[1]
        )
    first_colors = _glb_mesh_colors(output_file, "BUILDING_001")
    second_colors = _glb_mesh_colors(output_file, "BUILDING_002")
    assert first_colors != second_colors


def test_multifloor_building_export_preserves_name_bounds_and_floor_colors(
    tmp_path,
):
    layout_data = _building_layout(
        [
            {
                "building_id": "BUILDING_FLOOR_EXPORT",
                "plot_id": "PLOT_001",
                "boundary": [[2, 2], [4, 2], [4, 5], [2, 5], [2, 2]],
                "floor_count": 2,
                "floor_height": 2.5,
                "base_elevation": 0.5,
                "color": [175, 85, 65, 255],
            }
        ]
    )
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout_data))
    )
    output_file = tmp_path / "multifloor_building.glb"

    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")

    assert "BUILDING_FLOOR_EXPORT" in loaded_scene.geometry
    loaded_building = loaded_scene.geometry["BUILDING_FLOOR_EXPORT"]
    assert _scene_geometry_bounds(loaded_scene, "BUILDING_FLOOR_EXPORT") == pytest.approx(
        _glb_y_up_bounds(scene.geometry["BUILDING_FLOOR_EXPORT"].bounds)
    )
    assert len(_glb_mesh_colors(output_file, "BUILDING_FLOOR_EXPORT")) >= 4
    for slab_name in (
        "BUILDING_FLOOR_EXPORT_FLOOR_02_SLAB",
    ):
        assert slab_name in loaded_scene.geometry
        loaded_slab = loaded_scene.geometry[slab_name]
        original_slab = scene.geometry[slab_name]
        assert _scene_geometry_bounds(loaded_scene, slab_name) == pytest.approx(
            _glb_y_up_bounds(original_slab.bounds)
        )
        assert _glb_mesh_colors(output_file, slab_name) == set(
            map(tuple, original_slab.visual.face_colors)
        )


def test_terrain_surface_follows_irregular_land_and_exports(tmp_path):
    from shapely.geometry import Point, Polygon

    land_boundary = [
        [0, 0],
        [8, 0],
        [8, 3],
        [5, 3],
        [5, 7],
        [0, 7],
        [0, 0],
    ]
    elevation_points = [
        [0, 0, 0],
        [8, 0, 1],
        [8, 3, 2],
        [5, 3, 1.5],
        [5, 7, 3],
        [0, 7, 0.5],
        [3, 2, 2],
    ]
    layout = load_layout_data(
        _write_layout(
            tmp_path, _terrain_layout(land_boundary, elevation_points)
        )
    )
    scene = generate_3d_layout(layout)
    terrain = scene.geometry["LAND_TERRAIN"]
    land_polygon = Polygon(land_boundary)

    assert "LAND_BASE" not in scene.geometry
    assert terrain.metadata["material_type"] == "terrain"
    assert terrain.bounds[0][:2] == pytest.approx([0, 0])
    assert terrain.bounds[1][:2] == pytest.approx([8, 7])
    assert terrain.bounds[0][2] == pytest.approx(0)
    assert terrain.bounds[1][2] == pytest.approx(3)
    assert terrain.is_winding_consistent
    assert all(
        land_polygon.covers(Point(vertex[0], vertex[1]))
        for vertex in terrain.vertices
    )

    edge_counts = {}
    for edge in terrain.edges_sorted:
        key = tuple(edge)
        edge_counts[key] = edge_counts.get(key, 0) + 1
    assert edge_counts
    assert max(edge_counts.values()) == 2
    projected_area = sum(
        abs(
            (triangle[1][0] - triangle[0][0])
            * (triangle[2][1] - triangle[0][1])
            - (triangle[1][1] - triangle[0][1])
            * (triangle[2][0] - triangle[0][0])
        )
        / 2
        for triangle in terrain.triangles
    )
    assert projected_area == pytest.approx(land_polygon.area)

    output_file = tmp_path / "irregular_terrain.glb"
    export_layout(scene, output_file)
    loaded_scene = trimesh.load(output_file, force="scene")
    assert "LAND_TERRAIN" in loaded_scene.geometry
    assert _scene_geometry_bounds(loaded_scene, "LAND_TERRAIN") == pytest.approx(
        _glb_y_up_bounds(terrain.bounds)
    )
    assert len(_glb_mesh_colors(output_file, "LAND_TERRAIN")) > 1


@pytest.mark.parametrize(
    "bounds",
    [
        ((-20, -5, -0.5), (20, 5, 3)),
        ((0, 0, 0), (12, 27, 8)),
    ],
)
def test_inspection_camera_views_fit_rectangular_and_irregular_bounds(bounds):
    views = get_scene_inspection_views(
        type("SceneWithBounds", (), {"bounds": bounds})()
    )

    assert set(views) == {"top", "isometric", "side"}
    for view in views.values():
        target = view["target"]
        direction = view["direction"]
        reference_up = (
            (0, 1, 0) if abs(direction[2]) > 0.99 else (0, 0, 1)
        )
        right_raw = (
            direction[1] * reference_up[2]
            - direction[2] * reference_up[1],
            direction[2] * reference_up[0]
            - direction[0] * reference_up[2],
            direction[0] * reference_up[1]
            - direction[1] * reference_up[0],
        )
        right_length = sum(value * value for value in right_raw) ** 0.5
        right = tuple(value / right_length for value in right_raw)
        up = (
            right[1] * direction[2] - right[2] * direction[1],
            right[2] * direction[0] - right[0] * direction[2],
            right[0] * direction[1] - right[1] * direction[0],
        )
        half_width = view["ortho_scale"] / 2
        half_height = half_width / view["aspect_ratio"]
        for x in (bounds[0][0], bounds[1][0]):
            for y in (bounds[0][1], bounds[1][1]):
                for z in (bounds[0][2], bounds[1][2]):
                    offset = (x - target[0], y - target[1], z - target[2])
                    horizontal = sum(
                        offset[axis] * right[axis] for axis in range(3)
                    )
                    vertical = sum(offset[axis] * up[axis] for axis in range(3))
                    assert abs(horizontal) <= half_width
                    assert abs(vertical) <= half_height
        assert view["position"] != target


def test_inspection_views_include_all_generated_scene_geometry(tmp_path):
    layout = _terrain_layout(
        [[0, 0], [15, 0], [15, 10], [0, 10], [0, 0]],
        [[0, 0, 0], [15, 0, 1], [15, 10, 2], [0, 10, 1], [7, 5, 1]],
    )
    layout["plots"] = [
        {
            "plot_id": "PLOT_CAMERA",
            "boundary": [[1, 1], [6, 1], [6, 6], [1, 6], [1, 1]],
        }
    ]
    layout["roads"] = [
        {
            "road_id": "ROAD_CAMERA",
            "boundary": [[8, 1], [11, 1], [11, 3], [8, 3], [8, 1]],
        }
    ]
    layout["buildings"] = [
        {
            "building_id": "BUILDING_CAMERA",
            "plot_id": "PLOT_CAMERA",
            "boundary": [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
            "floor_count": 2,
            "floor_height": 2,
            "roof_type": "gable",
        }
    ]
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )
    views = get_scene_inspection_views(scene)

    assert scene.bounds[1][2] > scene.geometry["LAND_TERRAIN"].bounds[1][2]
    for view in views.values():
        assert view["target"] == pytest.approx(
            (scene.bounds[0] + scene.bounds[1]) / 2
        )


@pytest.mark.parametrize(
    ("bounds", "margin", "aspect_ratio", "error_message"),
    [
        (((0, 0), (1, 1)), 1.15, 4 / 3, "bounds must"),
        (((2, 0, 0), (1, 1, 1)), 1.15, 4 / 3, "minimum"),
        (((0, 0, 0), (1, 1, 1)), 1, 4 / 3, "margin"),
        (((0, 0, 0), (1, 1, 1)), 1.15, 0, "aspect_ratio"),
    ],
)
def test_inspection_camera_rejects_invalid_framing_inputs(
    bounds, margin, aspect_ratio, error_message
):
    with pytest.raises(ValueError, match=error_message):
        from camera_utils import inspection_camera_views

        inspection_camera_views(
            bounds, margin=margin, aspect_ratio=aspect_ratio
        )


def test_terrain_elevates_plots_roads_shared_areas_buildings_and_roofs(tmp_path):
    land_boundary = [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]]
    plots = [
        {
            "plot_id": "PLOT_TERRAIN",
            "height": 0.5,
            "boundary": [[1, 1], [4, 1], [4, 4], [1, 4], [1, 1]],
        }
    ]
    roads = [
        {
            "road_id": "ROAD_TERRAIN",
            "height": 0.08,
            "boundary": [[5, 1], [9, 1], [9, 2], [5, 2], [5, 1]],
        }
    ]
    parks = [
        {
            "area_id": "PARK_TERRAIN",
            "boundary": [[5, 4], [8, 4], [8, 7], [5, 7], [5, 4]],
        }
    ]
    buildings = [
        {
            "building_id": "BUILDING_TERRAIN",
            "plot_id": "PLOT_TERRAIN",
            "boundary": [[2, 2], [3, 2], [3, 3], [2, 3], [2, 2]],
            "floor_count": 2,
            "floor_height": 1.5,
        }
    ]
    base_layout = {
        "coordinate_system": "local_meters",
        "units": "meters",
        "land_boundary": land_boundary,
        "plots": plots,
        "roads": roads,
        "parks": parks,
        "buildings": buildings,
    }
    feature_points = [
        *land_boundary[:-1],
        *plots[0]["boundary"][:-1],
        *roads[0]["boundary"][:-1],
        *parks[0]["boundary"][:-1],
        *buildings[0]["boundary"][:-1],
        [5, 5],
    ]
    unique_points = list({(point[0], point[1]) for point in feature_points})
    elevation_points = [
        [x, y, 0.1 * x + 0.2 * y] for x, y in unique_points
    ]
    terrain_layout = {
        **base_layout,
        "terrain": {"elevation_points": elevation_points},
    }
    flat_scene = generate_3d_layout(
        load_layout_data(
            _write_layout(tmp_path, base_layout, "flat_layout.json")
        )
    )
    terrain = load_layout_data(
        _write_layout(tmp_path, terrain_layout, "terrain_layout.json")
    )
    terrain_scene = generate_3d_layout(terrain)
    assert "LAND_BASE" in flat_scene.geometry
    assert "LAND_TERRAIN" not in flat_scene.geometry
    assert "LAND_TERRAIN" in terrain_scene.geometry

    road_name = next(
        name
        for name, mesh in terrain_scene.geometry.items()
        if mesh.metadata.get("material_type") == "asphalt"
    )
    feature_names = [
        "PLOT_TERRAIN",
        road_name,
        "PARK_TERRAIN",
        "BUILDING_TERRAIN",
        "BUILDING_TERRAIN_FLOOR_02_SLAB",
        "BUILDING_TERRAIN_ROOF",
    ]
    for name in feature_names:
        flat_vertices = flat_scene.geometry[name].vertices
        terrain_vertices = terrain_scene.geometry[name].vertices
        assert terrain_vertices[:, :2] == pytest.approx(flat_vertices[:, :2])
        for flat_vertex, terrain_vertex in zip(flat_vertices, terrain_vertices):
            expected_elevation = 0.1 * flat_vertex[0] + 0.2 * flat_vertex[1]
            assert terrain_vertex[2] == pytest.approx(
                flat_vertex[2] + expected_elevation
            )


def test_invalid_terrain_points_are_rejected(tmp_path):
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        [[0, 0, 1], [10, 0, 1], [0, 10, 1]],
    )

    with pytest.raises(ValueError, match="must cover the land boundary"):
        load_layout_data(_write_layout(tmp_path, layout))


@pytest.mark.parametrize(
    ("elevation_points", "error_message"),
    [
        ([], "at least 3 points"),
        (
            [[0, 0, 1], [10, 0, 1], [0, 10, 1], [0, 0, 2]],
            "unique x/y",
        ),
        (
            [[0, 0, 1], [10, 0, 1], [0, 10, True]],
            "finite x, y and z",
        ),
        (
            [[0, 0, 1], [10, 0, 1], [0, 10, float("inf")]],
            "finite x, y and z",
        ),
        (
            [[0, 0, 1], [10, 0, 1], [0, 10, 10**400]],
            "finite x, y and z",
        ),
        (
            [[0, 0, 0], [5, 5, 1], [10, 10, 2]],
            "two-dimensional area",
        ),
    ],
)
def test_invalid_terrain_samples_fail_with_clear_validation(
    tmp_path, elevation_points, error_message
):
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        elevation_points,
    )

    with pytest.raises(ValueError, match=error_message):
        load_layout_data(_write_layout(tmp_path, layout))


def test_large_terrain_uses_spatial_lookup_and_preserves_sampled_elevations(
    tmp_path,
):
    land_boundary = [[0, 0], [24, 0], [24, 24], [0, 24], [0, 0]]
    elevation_points = [
        [x, y, 0.01 * x + 0.02 * y]
        for x in range(25)
        for y in range(25)
    ]
    layout = _terrain_layout(land_boundary, elevation_points)
    layout["plots"] = [
        {
            "plot_id": "PLOT_DENSE_TERRAIN",
            "boundary": [[2, 2], [22, 2], [22, 22], [2, 22], [2, 2]],
        }
    ]

    parsed_layout = load_layout_data(_write_layout(tmp_path, layout))
    terrain = parsed_layout["terrain"]
    scene = generate_3d_layout(parsed_layout)

    assert len(terrain["source_triangles"]) > 1000
    assert len(scene.geometry["LAND_TERRAIN"].faces) > 1000
    plot = scene.geometry["PLOT_DENSE_TERRAIN"]
    for x, y, z in plot.vertices:
        ground_elevation = 0.01 * x + 0.02 * y
        assert z == pytest.approx(ground_elevation) or z == pytest.approx(
            ground_elevation + 0.5
        )
    assert terrain["elevation_cache"]


def test_layout_without_terrain_keeps_the_existing_flat_land_base(tmp_path):
    layout = _terrain_layout(
        [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
        [[0, 0, 1], [10, 0, 1], [10, 10, 1]],
    )
    layout.pop("terrain")
    scene = generate_3d_layout(
        load_layout_data(_write_layout(tmp_path, layout))
    )

    assert "LAND_BASE" in scene.geometry
    assert "LAND_TERRAIN" not in scene.geometry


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


def test_mesh_optimization_removes_exact_duplicates_and_degenerate_faces():
    vertices = [
        [0, 0, 0],
        [1, 0, 0],
        [0, 1, 0],
        [0, 0, 1],
        [0, 0, 0],
    ]
    faces = [
        [0, 2, 1],
        [0, 1, 3],
        [0, 3, 2],
        [1, 2, 3],
        [4, 2, 1],
        [0, 0, 1],
    ]
    mesh = trimesh.Trimesh(vertices=vertices, faces=faces, process=False)
    mesh.visual.face_colors = [
        [index * 20, 80, 120, 255] for index in range(len(faces))
    ]

    optimized = optimize_mesh(mesh)

    assert len(optimized.vertices) == 4
    assert len(optimized.faces) == 4
    assert optimized.is_watertight
    assert optimized.volume == pytest.approx(1 / 6)
    assert len(optimized.visual.face_colors) == 4
    assert np.all(optimized.area_faces > 0)


def test_mesh_optimization_preserves_tiny_valid_faces_and_vertex_colors():
    tiny_mesh = trimesh.Trimesh(
        vertices=[[0, 0, 0], [1e-9, 0, 0], [0, 1e-9, 0]],
        faces=[[0, 1, 2]],
        process=False,
    )
    optimize_mesh(tiny_mesh)

    assert len(tiny_mesh.faces) == 1
    assert tiny_mesh.area == pytest.approx(0.5e-18)

    colored_mesh = trimesh.Trimesh(
        vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 0]],
        faces=[[0, 1, 2], [3, 1, 2]],
        process=False,
    )
    colors = [
        [255, 0, 0, 255],
        [0, 255, 0, 255],
        [0, 0, 255, 255],
        [255, 255, 0, 255],
    ]
    colored_mesh.visual.vertex_colors = colors
    optimize_mesh(colored_mesh)

    assert len(colored_mesh.vertices) == 4
    assert colored_mesh.visual.vertex_colors.tolist() == colors


def test_optimized_large_layout_preserves_scene_names_and_glb_geometry(tmp_path):
    layout = load_layout_data(
        BASE_DIR / "samples" / "large_multi_plot_layout.json"
    )
    scene = generate_3d_layout(layout)
    original_names = set(scene.geometry)
    original_bounds = {
        name: mesh.bounds.tolist() for name, mesh in scene.geometry.items()
    }

    for mesh in scene.geometry.values():
        assert np.all(np.isfinite(mesh.vertices))
        assert np.all(mesh.unique_faces())
        assert np.all(mesh.area_faces > 0)
        assert len(set(map(tuple, mesh.vertices))) == len(mesh.vertices)

    output_file = tmp_path / "optimized_large_layout.glb"
    export_layout(scene, output_file)
    reloaded = trimesh.load(output_file)

    assert set(reloaded.geometry) == original_names
    for name in original_names:
        np.testing.assert_allclose(
            _scene_geometry_bounds(reloaded, name),
            _glb_y_up_bounds(original_bounds[name]),
            rtol=1e-6,
            atol=1e-5,
        )