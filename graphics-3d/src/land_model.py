import math

import trimesh
from shapely.geometry import Polygon


def create_3d_land(polygon: Polygon, thickness=0.5):
    """
    Generate a solid 3D land parcel from a 2D polygon.
    """

    if polygon.is_empty or not polygon.is_valid:
        raise ValueError("Invalid land boundary.")

    if thickness <= 0:
        raise ValueError("Thickness must be positive.")

    mesh = trimesh.creation.extrude_polygon(
        polygon,
        height=thickness
    )

    # Give the top, bottom and sides distinct colours.
    colors = []

    for face in mesh.faces:
        normal_z = mesh.face_normals[len(colors)][2]

        if normal_z > 0.9:
            colors.append([65, 150, 75, 255])  # Top: green
        elif normal_z < -0.9:
            colors.append([90, 110, 75, 255])  # Bottom
        else:
            colors.append([125, 100, 65, 255])  # Sides: brown

    mesh.visual.face_colors = colors

    return mesh


def export_3d_land(mesh, output_path):
    export_mesh = mesh.copy()
    rotation = trimesh.transformations.rotation_matrix(
        math.radians(-90), [1, 0, 0]
    )
    export_mesh.apply_transform(rotation)
    export_mesh.export(output_path)
    print(f"3D land model exported: {output_path}")
