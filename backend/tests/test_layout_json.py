import math

import pytest

from app.layout_json import validate_layout_json


BOUNDARY = [[0.0, 0.0], [20.0, 0.0], [20.0, 10.0], [0.0, 10.0]]


def valid_layout():
    return {
        "schema_version": "1.0",
        "land_id": "VALID_LAYOUT",
        "coordinate_system": "local_meters",
        "coordinate_order": "x_y",
        "units": "meters",
        "land_boundary": BOUNDARY,
        "boundary": BOUNDARY,
        "land_area": 200.0,
        "perimeter": 60.0,
        "road": {
            "width": 2.0,
            "area": 40.0,
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0.0, 4.0], [20.0, 4.0], [20.0, 6.0], [0.0, 6.0], [0.0, 4.0]]],
            },
        },
        "setbacks": {
            "distance": 1.0,
            "area": 0.0,
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0.0, 0.0], [20.0, 0.0], [20.0, 1.0], [0.0, 1.0], [0.0, 0.0]]],
            },
        },
        "common_areas": [],
        "plots": [
            {
                "plot_id": "PLOT_001",
                "width": 4.0,
                "length": 3.0,
                "area": 12.0,
                "perimeter": 14.0,
                "boundary": [[1.0, 7.0], [5.0, 7.0], [5.0, 10.0], [1.0, 10.0]],
            }
        ],
        "total_plot_area": 12.0,
    }


def test_valid_layout_json_passes_validation():
    report = validate_layout_json(valid_layout())

    assert report["is_valid"] is True
    assert report["layout_type"] == "subdivision"
    assert report["total_plots"] == 1


def test_layout_json_rejects_duplicate_plot_ids():
    document = valid_layout()
    document["plots"].append(
        {
            **document["plots"][0],
            "boundary": [[6.0, 7.0], [10.0, 7.0], [10.0, 10.0], [6.0, 10.0]],
        }
    )
    document["total_plot_area"] = 24.0

    with pytest.raises(ValueError, match="Duplicate plot ID"):
        validate_layout_json(document)


def test_layout_json_rejects_plot_outside_land():
    document = valid_layout()
    document["plots"][0]["boundary"] = [
        [19.0, 7.0],
        [23.0, 7.0],
        [23.0, 10.0],
        [19.0, 10.0],
    ]
    document["plots"][0]["width"] = 4.0

    with pytest.raises(ValueError, match="outside the land boundary"):
        validate_layout_json(document)


@pytest.mark.parametrize(
    "document",
    [
        {
            "coordinate_system": "EPSG:4326",
            "units": "meters",
            "boundary": BOUNDARY,
        },
        {
            "coordinate_system": "local_meters",
            "units": "feet",
            "boundary": BOUNDARY,
        },
        {
            "coordinate_system": "local_meters",
            "units": "meters",
            "boundary": [[0.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        },
    ],
)
def test_layout_json_rejects_invalid_artifact_metadata(document):
    with pytest.raises(ValueError):
        validate_layout_json(document)


def test_layout_json_accepts_finite_single_land_document():
    document = {
        "coordinate_system": "local_meters",
        "coordinate_order": "x_y",
        "units": "meters",
        "boundary": BOUNDARY,
        "area": 200.0,
        "perimeter": 60.0,
    }

    report = validate_layout_json(document)

    assert report["layout_type"] == "single_land"
    assert math.isclose(report["land_area"], 200.0)
