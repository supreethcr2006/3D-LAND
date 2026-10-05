from fastapi import FastAPI, HTTPException

from app.config import APP_TITLE, APP_VERSION
from app.geometry import validate_boundary
from app.schemas import BoundaryRequest, BoundaryValidationResult


app = FastAPI(title=APP_TITLE, version=APP_VERSION)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "LandGen 3D backend is running."}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.post("/api/v1/boundaries/validate", response_model=BoundaryValidationResult)
def validate_boundary_endpoint(request: BoundaryRequest) -> BoundaryValidationResult:
    try:
        result = validate_boundary(request.coordinates)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return BoundaryValidationResult(**result)
