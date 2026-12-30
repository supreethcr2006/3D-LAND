"""Geometry-first internal circulation networks for subdivision layouts."""

from __future__ import annotations

from math import ceil, floor
from typing import Any

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union


ROAD_NETWORK_PREFERENCES = ("auto", "adaptive", "spine", "grid", "branching", "loop")
_GEOMETRY_TOLERANCE = 1e-8
_MAX_ROAD_INTERVALS = 200


def _parts(geometry, geometry_type: str) -> list:
    if geometry.geom_type == geometry_type:
        return [geometry]
    return [
        part
        for item in getattr(geometry, "geoms", ())
        for part in _parts(item, geometry_type)
    ]


def _bounded_positions(origin: float, lower: float, upper: float, spacing: float) -> list[float]:
    if spacing <= 0 or upper <= lower:
        return []
    spacing = max(spacing, (upper - lower) / _MAX_ROAD_INTERVALS)
    first = ceil((lower - origin - _GEOMETRY_TOLERANCE) / spacing)
    last = floor((upper - origin + _GEOMETRY_TOLERANCE) / spacing)
    return [
        origin + step * spacing
        for step in range(first, last + 1)
        if lower + _GEOMETRY_TOLERANCE < origin + step * spacing
        < upper - _GEOMETRY_TOLERANCE
    ]


def road_network_preferences(
    land: Polygon,
    preference: str,
) -> list[str]:
    """Return bounded feasible topology candidates in shape-aware order."""
    if preference not in ROAD_NETWORK_PREFERENCES:
        raise ValueError(
            "Road-network preference must be auto, adaptive, spine, grid, branching, or loop."
        )
    if preference != "auto":
        return [preference]

    min_x, min_y, max_x, max_y = land.bounds
    width = max_x - min_x
    height = max_y - min_y
    aspect_ratio = max(width, height) / min(width, height)
    rectangularity = land.area / (width * height)
    if rectangularity >= 0.85 and aspect_ratio <= 2.5:
        return ["grid", "branching", "loop", "spine"]
    if aspect_ratio > 2.5:
        return ["branching", "spine", "grid", "loop"]
    return ["adaptive", "branching", "spine", "grid", "loop"]


def _access_route(land: Polygon, interior) -> tuple[LineString, Point, Point]:
    target = interior.representative_point() if not interior.is_empty else land.representative_point()
    entrance, anchor = nearest_points(land.boundary, target)
    candidates = [
        LineString(
            [
                (entrance.x, entrance.y),
                (entrance.x, anchor.y),
                (anchor.x, anchor.y),
            ]
        ),
        LineString(
            [
                (entrance.x, entrance.y),
                (anchor.x, entrance.y),
                (anchor.x, anchor.y),
            ]
        ),
        LineString([(entrance.x, entrance.y), (anchor.x, anchor.y)]),
    ]
    valid = [
        line
        for line in candidates
        if line.is_valid
        and line.length > _GEOMETRY_TOLERANCE
        and land.buffer(_GEOMETRY_TOLERANCE).covers(line)
    ]
    if not valid:
        raise ValueError("No internal road route can connect to a proposed entrance.")
    return min(valid, key=lambda line: line.length), entrance, anchor


def _axis_access_route(
    land: Polygon,
    interior,
) -> tuple[LineString, Point, Point]:
    anchor = interior.representative_point()
    min_x, min_y, max_x, max_y = land.bounds
    axis = (
        LineString([(min_x, anchor.y), (max_x, anchor.y)])
        if max_x - min_x >= max_y - min_y
        else LineString([(anchor.x, min_y), (anchor.x, max_y)])
    )
    components = _parts(axis.intersection(land), "LineString")
    connected_components = [
        component
        for component in components
        if component.distance(anchor) <= _GEOMETRY_TOLERANCE
    ]
    for component in connected_components:
        endpoints = [
            Point(component.coords[0]),
            Point(component.coords[-1]),
        ]
        boundary_endpoints = [
            point
            for point in endpoints
            if land.boundary.distance(point) <= _GEOMETRY_TOLERANCE
        ]
        if not boundary_endpoints:
            continue
        entrance = min(
            boundary_endpoints,
            key=lambda point: (point.x, point.y),
        )
        route = LineString(
            [(entrance.x, entrance.y), (anchor.x, anchor.y)]
        )
        if land.buffer(_GEOMETRY_TOLERANCE).covers(route):
            return route, entrance, anchor
    return _access_route(land, interior)


def _clip_lines(lines: list[LineString], geometry) -> list[LineString]:
    clipped = []
    for line in lines:
        if line.is_empty or line.length <= _GEOMETRY_TOLERANCE:
            continue
        clipped.extend(
            part
            for part in _parts(line.intersection(geometry), "LineString")
            if part.length > _GEOMETRY_TOLERANCE
        )
    return clipped


def _network_lines(
    land: Polygon,
    interior,
    anchor: Point,
    route: LineString,
    road_width: float,
    plot_width: float,
    plot_length: float,
    preference: str,
) -> list[tuple[str, list[LineString]]]:
    min_x, min_y, max_x, max_y = interior.bounds
    land_min_x, land_min_y, land_max_x, land_max_y = land.bounds
    pitch_x = max(road_width + plot_width, road_width * 2)
    pitch_y = max(road_width + plot_length, road_width * 2)
    axis_is_horizontal = (max_x - min_x) >= (max_y - min_y)

    if preference == "adaptive":
        land_width = land.bounds[2] - land.bounds[0]
        land_height = land.bounds[3] - land.bounds[1]
        rectangularity = land.area / (land_width * land_height)
        preference = (
            "grid"
            if rectangularity >= 0.82
            and max(land_width, land_height) / min(land_width, land_height) <= 2.5
            else "branching"
            if max(land_width, land_height) / min(land_width, land_height) > 1.8
            else "spine"
        )

    groups: list[tuple[str, list[LineString]]] = [
        ("primary_access", [route])
    ]
    if preference == "spine":
        axis = (
            LineString([(land_min_x, anchor.y), (land_max_x, anchor.y)])
            if axis_is_horizontal
            else LineString([(anchor.x, land_min_y), (anchor.x, land_max_y)])
        )
        groups.append(("primary_access", _clip_lines([axis], land)))
    elif preference == "branching":
        if axis_is_horizontal:
            spine = LineString([(land_min_x, anchor.y), (land_max_x, anchor.y)])
            branch_positions = _bounded_positions(
                anchor.x, min_x, max_x, pitch_x * 2
            )
            branches = [
                LineString([(x, min_y), (x, max_y)])
                for x in branch_positions
            ]
        else:
            spine = LineString([(anchor.x, land_min_y), (anchor.x, land_max_y)])
            branch_positions = _bounded_positions(
                anchor.y, min_y, max_y, pitch_y * 2
            )
            branches = [
                LineString([(min_x, y), (max_x, y)])
                for y in branch_positions
            ]
        groups.extend(
            [
                ("primary_access", _clip_lines([spine], interior)),
                ("secondary", _clip_lines(branches, interior)),
            ]
        )
    elif preference == "grid":
        verticals = [
            LineString([(x, min_y), (x, max_y)])
            for x in _bounded_positions(anchor.x, min_x, max_x, pitch_x)
        ]
        horizontals = [
            LineString([(min_x, y), (max_x, y)])
            for y in _bounded_positions(anchor.y, min_y, max_y, pitch_y)
        ]
        verticals.append(LineString([(anchor.x, min_y), (anchor.x, max_y)]))
        horizontals.append(LineString([(min_x, anchor.y), (max_x, anchor.y)]))
        groups.extend(
            [
                ("secondary", _clip_lines(verticals, interior)),
                ("cross", _clip_lines(horizontals, interior)),
            ]
        )
    elif preference == "loop":
        inset = max(road_width, min(pitch_x, pitch_y) / 2)
        ring_bounds = (
            min_x + inset,
            min_y + inset,
            max_x - inset,
            max_y - inset,
        )
        ring_min_x, ring_min_y, ring_max_x, ring_max_y = ring_bounds
        if (
            ring_max_x - ring_min_x <= road_width
            or ring_max_y - ring_min_y <= road_width
        ):
            raise ValueError("The parcel is too small for a loop road network.")
        ring = LineString(
            [
                (ring_min_x, ring_min_y),
                (ring_max_x, ring_min_y),
                (ring_max_x, ring_max_y),
                (ring_min_x, ring_max_y),
                (ring_min_x, ring_min_y),
            ]
        )
        clipped_ring = _clip_lines([ring], interior)
        if not clipped_ring or not interior.buffer(_GEOMETRY_TOLERANCE).covers(ring):
            raise ValueError("The parcel shape does not support a contained loop road.")
        ring_point = nearest_points(ring, anchor)[0]
        connector = LineString(
            [*route.coords, (ring_point.x, ring_point.y)]
        )
        if not land.buffer(_GEOMETRY_TOLERANCE).covers(connector):
            raise ValueError("The parcel shape cannot connect the loop to its entrance.")
        groups.extend(
            [
                ("primary_access", [connector]),
                ("secondary", clipped_ring),
            ]
        )
    else:
        raise ValueError(f"Unsupported road-network preference '{preference}'.")

    return [
        (road_type, _clip_lines(lines, land))
        for road_type, lines in groups
        if lines
    ]


def build_road_network(
    land: Polygon,
    road_width: float,
    setback_distance: float,
    plot_width: float,
    plot_length: float,
    preference: str,
) -> dict[str, Any]:
    """Create connected, contained road corridors and a proposed land entrance."""
    if preference not in ROAD_NETWORK_PREFERENCES[1:]:
        raise ValueError("A concrete road-network preference is required.")
    if road_width <= 0 or setback_distance < 0:
        raise ValueError("Road width must be positive and setback non-negative.")

    interior = land.buffer(-setback_distance)
    if interior.is_empty:
        raise ValueError("Setback leaves no buildable land for the road network.")
    route, entrance, anchor = _axis_access_route(land, interior)
    groups = _network_lines(
        land,
        interior,
        anchor,
        route,
        road_width,
        plot_width,
        plot_length,
        preference,
    )

    segment_geometries = []
    segments: list[dict[str, Any]] = []
    for road_type, lines in groups:
        for index, line in enumerate(lines, start=1):
            corridor = line.buffer(
                road_width / 2,
                cap_style="flat",
                join_style="mitre",
            ).intersection(land)
            if corridor.is_empty or corridor.area <= _GEOMETRY_TOLERANCE:
                continue
            segment_geometries.append(corridor)
            segments.append(
                {
                    "road_id": f"{road_type.upper()}_{index:03d}",
                    "road_type": road_type,
                    "width": float(road_width),
                    "centerline": line,
                    "geometry": corridor,
                }
            )

    if not segment_geometries:
        raise ValueError("No road segments fit inside the permitted land boundary.")
    road = unary_union(segment_geometries).intersection(land)
    components = _parts(road, "Polygon")
    entry_point = Point(entrance.x, entrance.y)
    connected = [
        component
        for component in components
        if component.distance(entry_point) <= _GEOMETRY_TOLERANCE
    ]
    if not connected:
        raise ValueError("The internal road network does not connect to its proposed entrance.")
    road = max(connected, key=lambda component: component.area)
    if not road.is_valid or not land.buffer(_GEOMETRY_TOLERANCE).covers(road):
        raise ValueError("The generated road network is invalid or outside the land boundary.")
    if not road.intersects(land.boundary):
        raise ValueError("The internal road network does not reach the land boundary.")

    filtered_segments = []
    for segment in segments:
        geometry = segment["geometry"].intersection(road)
        if geometry.is_empty or geometry.area <= _GEOMETRY_TOLERANCE:
            continue
        centerline = segment["centerline"].intersection(road)
        if centerline.is_empty:
            continue
        filtered_segments.append(
            {
                **segment,
                "centerline": centerline,
                "geometry": geometry,
                "area": float(geometry.area),
            }
        )
    if not filtered_segments:
        raise ValueError("The connected road network contains no usable road segments.")

    resolved_preference = preference
    if preference == "adaptive":
        land_width = land.bounds[2] - land.bounds[0]
        land_height = land.bounds[3] - land.bounds[1]
        rectangularity = land.area / (land_width * land_height)
        resolved_preference = (
            "grid"
            if rectangularity >= 0.82
            and max(land_width, land_height) / min(land_width, land_height) <= 2.5
            else "branching"
            if max(land_width, land_height) / min(land_width, land_height) > 1.8
            else "spine"
        )

    return {
        "geometry": road,
        "area": float(road.area),
        "width": float(road_width),
        "configuration": resolved_preference,
        "entrance": {
            "coordinates": [float(entrance.x), float(entrance.y)],
            "status": "proposed",
            "external_public_road_verified": False,
        },
        "connected": True,
        "segments": filtered_segments,
    }
