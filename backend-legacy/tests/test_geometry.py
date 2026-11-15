import pytest

from app.geometry import validate_polygon


RECTANGULAR_PARCEL = {
    "type": "Polygon",
    "coordinates": [[[0, 0], [60, 0], [60, 40], [0, 40], [0, 0]]],
}


def test_valid_rectangular_parcel_measurements() -> None:
    result = validate_polygon(RECTANGULAR_PARCEL)

    assert result["valid"] is True
    assert result["area_sqm"] == 2400.0
    assert result["perimeter_m"] == 200.0
    assert result["bounding_box"] == [0.0, 0.0, 60.0, 40.0]


def test_rejects_self_intersecting_polygon() -> None:
    bow_tie = {
        "type": "Polygon",
        "coordinates": [[[0, 0], [2, 2], [0, 2], [2, 0], [0, 0]]],
    }

    with pytest.raises(ValueError, match="Invalid polygon geometry"):
        validate_polygon(bow_tie)