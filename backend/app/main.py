import logging

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from app.config import APP_TITLE, APP_VERSION, FRONTEND_ORIGINS, MAX_UPLOAD_SIZE_BYTES
from app.graphics_integration import (
    GraphicsGenerationError,
    InvalidLandIdError,
    LandIdConflictError,
    generate_land_artifacts,
    get_land_model_path,
)
from app.geometry import validate_boundary
from app.schemas import (
    BoundaryRequest,
    BoundaryValidationResult,
    LandGenerationRequest,
    LandGenerationResult,
)
from app.survey_files import parse_survey_csv


logger = logging.getLogger(__name__)

app = FastAPI(title=APP_TITLE, version=APP_VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(FRONTEND_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "3D LAND backend is running."}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


def _validate_coordinates(
    coordinates: list[tuple[float, float]],
) -> BoundaryValidationResult:
    try:
        return BoundaryValidationResult(**validate_boundary(coordinates))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


async def _read_survey_coordinates(file: UploadFile) -> list[tuple[float, float]]:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Only .csv survey files are supported.")

    content = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Survey file exceeds the upload size limit.")
    if not content.strip() or not content.removeprefix(b"\xef\xbb\xbf").strip():
        raise HTTPException(status_code=400, detail="Survey file is empty.")

    try:
        request = BoundaryRequest(coordinates=parse_survey_csv(content))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return request.coordinates


def _generate_land_response(
    validation: BoundaryValidationResult,
    land_id: str | None,
    name: str,
    http_request: Request,
) -> LandGenerationResult:
    try:
        resolved_land_id = generate_land_artifacts(
            validation.model_dump(),
            land_id,
            name,
        )
    except InvalidLandIdError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except LandIdConflictError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except GraphicsGenerationError as error:
        logger.exception("3D model generation failed.")
        raise HTTPException(status_code=500, detail=str(error)) from error

    return LandGenerationResult(
        **validation.model_dump(),
        land_id=resolved_land_id,
        name=name,
        model_download_url=str(
            http_request.url_for("download_land_model", land_id=resolved_land_id)
        ),
    )


@app.post("/api/v1/boundaries/validate", response_model=BoundaryValidationResult)
def validate_boundary_endpoint(request: BoundaryRequest) -> BoundaryValidationResult:
    return _validate_coordinates(request.coordinates)


@app.post("/api/v1/boundaries/upload", response_model=BoundaryValidationResult)
async def upload_boundary(file: UploadFile = File(...)) -> BoundaryValidationResult:
    coordinates = await _read_survey_coordinates(file)
    return _validate_coordinates(coordinates)


@app.post("/api/v1/lands", response_model=LandGenerationResult)
def create_land(
    request: LandGenerationRequest,
    http_request: Request,
) -> LandGenerationResult:
    validation = _validate_coordinates(request.coordinates)
    return _generate_land_response(
        validation,
        request.land_id,
        request.name,
        http_request,
    )


@app.post("/api/v1/lands/upload", response_model=LandGenerationResult)
async def create_land_from_upload(
    http_request: Request,
    file: UploadFile = File(...),
    land_id: str | None = Form(default=None),
    name: str = Form(default="Land Parcel", min_length=1, max_length=200),
) -> LandGenerationResult:
    coordinates = await _read_survey_coordinates(file)
    validation = _validate_coordinates(coordinates)
    return await run_in_threadpool(
        _generate_land_response,
        validation,
        land_id,
        name,
        http_request,
    )


@app.get(
    "/api/v1/lands/{land_id}/model",
    name="download_land_model",
    response_class=FileResponse,
)
def download_land_model(land_id: str) -> FileResponse:
    try:
        model_path = get_land_model_path(land_id)
    except (FileNotFoundError, InvalidLandIdError) as error:
        raise HTTPException(status_code=404, detail="Land model not found.") from error
    return FileResponse(
        model_path,
        media_type="model/gltf-binary",
        filename=model_path.name,
    )
