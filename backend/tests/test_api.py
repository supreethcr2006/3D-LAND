import json

import pytest
from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)
RECTANGLE = [[0, 0], [60, 0], [60, 40], [0, 40], [0, 0]]


def test_root_identifies_backend():
    response = client.get("/")
    assert response.status_code == 200
    assert "LandGen 3D backend" in response.json()["message"]


def test_health_is_healthy():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_valid_boundary_returns_metrics():
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": RECTANGLE})
    assert response.status_code == 200
    assert response.json() == {
        "area": 2400.0,
        "perimeter": 200.0,
        "bounding_box": [0.0, 0.0, 60.0, 40.0],
    }


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"coordinates": "not-a-polygon"},
        {"coordinates": [[0, 0], [1, 1]]},
        {"coordinates": [[0, 0], [1, 0, 0], [1, 1], [0, 0]]},
    ],
)
def test_malformed_boundary_requests_return_422(payload):
    response = client.post("/api/v1/boundaries/validate", json=payload)
    assert response.status_code == 422


def test_invalid_self_intersecting_polygon_returns_422():
    coordinates = [[0, 0], [2, 2], [0, 2], [2, 0], [0, 0]]
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": coordinates})
    assert response.status_code == 422
    assert "Invalid boundary polygon" in response.json()["detail"]


def test_zero_area_polygon_returns_422():
    coordinates = [[0, 0], [1, 1], [2, 2], [0, 0]]
    response = client.post("/api/v1/boundaries/validate", json={"coordinates": coordinates})
    assert response.status_code == 422


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_coordinates_return_422(value):
    coordinates = [[0, 0], [value, 0], [1, 1], [0, 0]]
    payload = json.dumps({"coordinates": coordinates}, allow_nan=True)
    response = client.post("/api/v1/boundaries/validate", content=payload)
    assert response.status_code == 422
