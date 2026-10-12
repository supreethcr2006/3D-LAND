from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from app.config import APP_TITLE, APP_VERSION, FRONTEND_ORIGINS, MAX_UPLOAD_SIZE_BYTES
from app.geometry import validate_boundary
from app.schemas import BoundaryRequest, BoundaryValidationResult
from app.survey_files import parse_survey_csv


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


@app.post("/api/v1/boundaries/validate", response_model=BoundaryValidationResult)
def validate_boundary_endpoint(request: BoundaryRequest) -> BoundaryValidationResult:
    try:
        result = validate_boundary(request.coordinates)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return BoundaryValidationResult(**result)


@app.post("/api/v1/boundaries/upload", response_model=BoundaryValidationResult)
async def upload_boundary(file: UploadFile = File(...)) -> BoundaryValidationResult:
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=415, detail="Only .csv survey files are supported.")

    content = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(status_code=413, detail="Survey file exceeds the upload size limit.")
    if not content.strip() or not content.removeprefix(b"\xef\xbb\xbf").strip():
        raise HTTPException(status_code=400, detail="Survey file is empty.")

    try:
        coordinates = parse_survey_csv(content)
        request = BoundaryRequest(coordinates=coordinates)
        result = validate_boundary(request.coordinates)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return BoundaryValidationResult(**result)
