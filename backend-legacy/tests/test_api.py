from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_endpoint() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_validate_rectangular_parcel() -> None:
    response = client.post(
        "/api/v1/boundaries/validate",
        json={
            "parcel_id": "parcel-001",
            "coordinate_system": "LOCAL_METERS",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[0, 0], [60, 0], [60, 40], [0, 40], [0, 0]]],
            },
        },
    )

    assert response.status_code == 200
    assert response.json() == {
        "parcel_id": "parcel-001",
        "valid": True,
        "area_sqm": 2400.0,
        "perimeter_m": 200.0,
        "bounding_box": [0.0, 0.0, 60.0, 40.0],
        "coordinate_system": "LOCAL_METERS",
        "message": "Polygon is valid.",
    }