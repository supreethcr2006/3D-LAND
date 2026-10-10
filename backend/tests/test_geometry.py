import pytest

from app.geometry import validate_boundary


RECTANGLE = [(0, 0), (60, 0), (60, 40), (0, 40), (0, 0)]


def test_calculates_area():
    assert validate_boundary(RECTANGLE)["area"] == 2400.0


def test_calculates_perimeter():
    assert validate_boundary(RECTANGLE)["perimeter"] == 200.0


def test_calculates_bounding_box():
    assert validate_boundary(RECTANGLE)["bounding_box"] == [0.0, 0.0, 60.0, 40.0]


@pytest.mark.parametrize("coordinates", [[], [(0, 0)] * 4, [(0, 0), (1, 1), (2, 2), (0, 0)]])
def test_rejects_empty_or_zero_area_boundaries(coordinates):
    with pytest.raises(ValueError):
        validate_boundary(coordinates)


def test_rejects_non_finite_coordinates():
    with pytest.raises(ValueError, match="finite"):
        validate_boundary([(0, 0), (float("inf"), 0), (1, 1), (0, 0)])
