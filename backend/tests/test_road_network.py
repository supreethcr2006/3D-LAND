import json

import pytest
from shapely.geometry import Polygon, shape
from shapely.ops import unary_union

from app.subdivision import export_land_layout_json, regenerate_land_layout


PARCELS = [
    pytest.param(
        [(0, 0), (40, 0), (40, 30), (0, 30)],
        id="rectangular",
    ),
    pytest.param(
        [(0, 0), (50, 0), (42, 28), (22, 35), (0, 26)],
        id="irregular",
    ),
    pytest.param(
        [(0, 0), (40, 0), (40, 15), (25, 15), (25, 30), (0, 30)],
        id="concave",
    ),
    pytest.param(
        [(0, 0), (160, 0), (160, 100), (0, 100)],
        id="large",
    ),
]


@pytest.mark.parametrize("boundary", PARCELS)
def test_generated_road_networks_provide_connected_frontage_and_area_accounting(
    boundary,
):
    layout = regenerate_land_layout(
        boundary,
        5,
        5,
        road_width=4,
        setback_distance=2,
        open_space_percentage=10,
    )
    document = json.loads(export_land_layout_json(boundary, layout))

    land = Polygon(boundary)
    road = shape(document["road"]["geometry"])
    setback = shape(document["setbacks"]["geometry"])
    common_area = unary_union(
        [shape(area["geometry"]) for area in document["common_areas"]]
    )
    plots = [
        (plot["plot_id"], Polygon(plot["boundary"]))
        for plot in document["plots"]
    ]
    segments = [
        shape(segment["geometry"])
        for segment in document["road_network"]["segments"]
    ]
    segment_union = unary_union(segments)

    assert plots
    assert document["road_network"]["connected"] is True
    assert document["road_network"]["entrance"]["status"] == "proposed"
    assert (
        document["road_network"]["entrance"]["external_public_road_verified"]
        is False
    )
    assert land.covers(road)
    assert road.intersection(common_area).area <= 1e-6
    assert setback.intersection(common_area).area <= 1e-6
    assert segment_union.symmetric_difference(road).area <= 1e-6
    assert segment_union.geom_type == "Polygon"
    assert all(
        segment["width"] == document["road"]["width"]
        for segment in document["road_network"]["segments"]
    )

    for plot_id, plot in plots:
        assert land.covers(plot)
        assert plot.boundary.intersection(road.boundary).length > 1e-6, plot_id
        assert plot.intersection(road).area <= 1e-6
        assert plot.intersection(setback).area <= 1e-6
        assert plot.intersection(common_area).area <= 1e-6

    for index, (_, first) in enumerate(plots):
        assert all(
            first.intersection(second).area <= 1e-6
            for _, second in plots[index + 1 :]
        )

    assert document["buildable_area"] == pytest.approx(
        document["total_plot_area"] + document["unused_area"]
    )
    assert land.area == pytest.approx(
        road.area
        + setback.area
        + common_area.area
        + document["buildable_area"]
    )
