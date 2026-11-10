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
