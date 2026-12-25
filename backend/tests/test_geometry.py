import pytest

from app.geometry import validate_boundary


RECTANGLE = [
    (0.0, 0.0),
    (60 / 111319.49, 0.0),
    (60 / 111319.49, 40 / 110574),
    (0.0, 40 / 110574),
    (0.0, 0.0),
]


def test_calculates_area():
    assert validate_boundary(RECTANGLE)["area"] == pytest.approx(2400.0, rel=1e-4)


def test_calculates_perimeter():
    assert validate_boundary(RECTANGLE)["perimeter"] == pytest.approx(
        200.0,
        rel=1e-4,
    )


def test_calculates_bounding_box():
    assert validate_boundary(RECTANGLE)["bounding_box"] == pytest.approx(
        [0.0, 0.0, 60.0, 40.0],
        abs=0.01,
    )


@pytest.mark.parametrize("coordinates", [[], [(0, 0)] * 4, [(0, 0), (1, 1), (2, 2), (0, 0)]])
def test_rejects_empty_or_zero_area_boundaries(coordinates):
    with pytest.raises(ValueError):
        validate_boundary(coordinates)


def test_rejects_non_finite_coordinates():
    with pytest.raises(ValueError, match="finite"):
        validate_boundary([(0, 0), (float("inf"), 0), (1, 1), (0, 0)])


@pytest.mark.parametrize(
    ("coordinates", "message"),
    [
        ([(0, 0), (1, 0), (1, 1), (0, 1)], "closed"),
        (
            [(0, 0), (1, 0), (1, 0), (0, 1), (0, 0)],
            "duplicate consecutive",
        ),
        ([(181, 0), (1, 0), (1, 1), (181, 0)], "Longitude"),
        (
            [(179, 10), (-179, 10), (-179, 11), (179, 11), (179, 10)],
            "antimeridian",
        ),
    ],
)
def test_rejects_unsupported_or_malformed_geographic_rings(coordinates, message):
    with pytest.raises(ValueError, match=message):
        validate_boundary(coordinates)


def test_projection_metadata_reconstructs_geographic_coordinates():
    from pyproj import CRS, Transformer

    result = validate_boundary(RECTANGLE)
    metadata = result["projection_metadata"]
    offset_x, offset_y = metadata["translation_offset_meters"]
    longitude, latitude = Transformer.from_crs(
        CRS.from_user_input(metadata["destination_crs"]),
        "EPSG:4326",
        always_xy=True,
    ).transform(
        result["local_coordinates"][1][0] + offset_x,
        result["local_coordinates"][1][1] + offset_y,
    )

    assert longitude == pytest.approx(RECTANGLE[1][0], abs=1e-8)
    assert latitude == pytest.approx(RECTANGLE[1][1], abs=1e-8)
