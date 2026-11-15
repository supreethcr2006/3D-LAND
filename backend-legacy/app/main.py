from fastapi import FastAPI, HTTPException

from app.config import API_PREFIX, API_VERSION, APP_NAME
from app.geometry import validate_polygon
from app.schemas import BoundaryValidationRequest, BoundaryValidationResponse

app = FastAPI(title=APP_NAME, version=API_VERSION)


@app.get("/")
def read_root() -> dict[str, str]:
    return {"name": APP_NAME, "version": API_VERSION, "status": "ok"}


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    f"{API_PREFIX}/boundaries/validate",
    response_model=BoundaryValidationResponse,
)
def validate_boundary(
    request: BoundaryValidationRequest,
) -> BoundaryValidationResponse:
    try:
        measurements = validate_polygon(request.geometry.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return BoundaryValidationResponse(
        parcel_id=request.parcel_id,
        coordinate_system=request.coordinate_system,
        message="Polygon is valid.",
        **measurements,
    )