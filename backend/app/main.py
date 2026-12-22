import logging
import json
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app import graphics_integration as graphics_integration_module
from app.config import APP_TITLE, APP_VERSION, FRONTEND_ORIGINS, MAX_UPLOAD_SIZE_BYTES
from app.graphics_integration import (
    GraphicsGenerationError,
    InvalidLandIdError,
    LandIdConflictError,
    generate_land_artifacts,
    get_land_model_path,
    normalize_land_id,
)
from app.geometry import validate_boundary
from app.land_classification import classify_land
from app.layout_comparison import compare_layouts
from app.layout_json import validate_layout_json
from app.schemas import (
    BoundaryRequest,
    BoundaryValidationResult,
    LandClassificationRequest,
    LandGenerationRequest,
    LandGenerationResult,
    LayoutComparisonRequest,
    PlanningValidationRequest,
)
from app.survey_files import parse_survey_csv
from app.subdivision import regenerate_land_layout, export_land_layout_json
from app.planning_rules import available_rule_sets, load_rule_set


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
    request: LandGenerationRequest,
    http_request: Request,
) -> LandGenerationResult:
    layout_payload = None
    layout_export = None
    boundary = validation.local_coordinates
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else None
    )
    try:
        resolved_generation_id = normalize_land_id(request.land_id)
    except InvalidLandIdError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    if request.plot_width is not None or request.plot_length is not None:
        if request.plot_width is None or request.plot_length is None:
            raise HTTPException(
                status_code=422,
                detail="plot_width and plot_length must be provided together.",
            )
        if request.min_plot_area is not None and request.plot_width * request.plot_length < request.min_plot_area:
            raise HTTPException(status_code=422, detail="Requested plot dimensions do not satisfy min_plot_area.")
        if request.max_plot_area is not None and request.plot_width * request.plot_length > request.max_plot_area:
            raise HTTPException(status_code=422, detail="Requested plot dimensions exceed max_plot_area.")

        try:
            layout = regenerate_land_layout(
                [(float(x), float(y)) for x, y in boundary],
                request.plot_width,
                request.plot_length,
                request.road_width,
                request.setback_distance,
                land_id=resolved_generation_id,
                open_space_percentage=request.open_space_percentage,
                preferred_orientation=request.preferred_orientation,
                extrusion_height=request.extrusion_height,
                building_height=request.building_height,
                requested_plot_count=request.requested_plot_count,
                land_type=request.land_type,
                government_rule_set=request.government_rule_set,
                planning_area=request.planning_area,
                minimum_plot_count=request.minimum_plot_count,
                maximum_plot_count=request.maximum_plot_count,
                planning_constraints=constraints,
            )
            layout_export = json.loads(
                export_land_layout_json(
                    [(float(x), float(y)) for x, y in boundary],
                    layout,
                    land_id=resolved_generation_id,
                )
            )
            layout_payload = layout_export
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    elif (
        request.minimum_plot_count is not None
        or request.maximum_plot_count is not None
        or request.min_plot_area is not None
        or request.max_plot_area is not None
        or constraints
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Plot dimensions are required when plot-area, plot-count, or "
                "planning constraints are supplied."
            ),
        )

    try:
        resolved_land_id = generate_land_artifacts(
            validation.model_dump(),
            resolved_generation_id,
            request.name,
            layout_payload,
            request.extrusion_height,
            request.building_height,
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
        name=request.name,
        model_download_url=str(
            http_request.url_for("download_land_model", land_id=resolved_land_id)
        ),
        classification=classify_land(validation.local_coordinates),
        layout=layout_payload,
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
        request,
        http_request,
    )


@app.post("/api/v1/lands/upload", response_model=LandGenerationResult)
async def create_land_from_upload(
    http_request: Request,
    file: UploadFile = File(...),
    land_id: str | None = Form(default=None),
    name: str = Form(default="Land Parcel", min_length=1, max_length=200),
    plot_width: float | None = Form(default=None),
    plot_length: float | None = Form(default=None),
    road_width: float = Form(default=4.0),
    setback_distance: float = Form(default=1.0),
    open_space_percentage: float = Form(default=10.0),
    preferred_orientation: Literal["auto", "normal", "rotated"] = Form(default="auto"),
    extrusion_height: float = Form(default=0.5),
    building_height: float | None = Form(default=None),
    requested_plot_count: int | None = Form(default=None, ge=1),
    minimum_plot_count: int | None = Form(default=None, ge=1),
    maximum_plot_count: int | None = Form(default=None, ge=1),
    min_plot_area: float | None = Form(default=None, ge=0),
    max_plot_area: float | None = Form(default=None, ge=0),
    planning_constraints: str | None = Form(
        default=None,
        description="Optional JSON object containing configurable structural constraints.",
    ),
    land_type: str | None = Form(default=None),
    government_rule_set: str | None = Form(default=None),
    planning_area: Literal[
        "karnataka_outside_lpa",
        "bengaluru_bda_declared_lpa",
        "other_declared_lpa",
        "india_central",
        "unknown",
    ] = Form(default="unknown"),
) -> LandGenerationResult:
    coordinates = await _read_survey_coordinates(file)
    validation = _validate_coordinates(coordinates)
    try:
        parsed_constraints = (
            json.loads(planning_constraints)
            if planning_constraints is not None
            else None
        )
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=422,
            detail="planning_constraints must contain a valid JSON object.",
        ) from error
    if parsed_constraints is not None and not isinstance(parsed_constraints, dict):
        raise HTTPException(
            status_code=422,
            detail="planning_constraints must contain a JSON object.",
        )
    try:
        generation_request = LandGenerationRequest(
            coordinates=coordinates,
            land_id=land_id,
            name=name,
            plot_width=plot_width,
            plot_length=plot_length,
            road_width=road_width,
            setback_distance=setback_distance,
            open_space_percentage=open_space_percentage,
            preferred_orientation=preferred_orientation,
            extrusion_height=extrusion_height,
            building_height=building_height,
            requested_plot_count=requested_plot_count,
            minimum_plot_count=minimum_plot_count,
            maximum_plot_count=maximum_plot_count,
            min_plot_area=min_plot_area,
            max_plot_area=max_plot_area,
            planning_constraints=parsed_constraints,
            land_type=land_type,
            government_rule_set=government_rule_set,
            planning_area=planning_area,
        )
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return await run_in_threadpool(
        _generate_land_response,
        validation,
        generation_request,
        http_request,
    )


@app.post("/api/v1/lands/classify")
def classify_land_endpoint(request: LandClassificationRequest) -> dict:
    validation = _validate_coordinates(request.coordinates)
    try:
        return classify_land(
            validation.local_coordinates,
            relative_tolerance=request.relative_tolerance,
            elongated_aspect_ratio=request.elongated_aspect_ratio,
            complex_vertex_threshold=request.complex_vertex_threshold,
            small_area_max=request.small_area_max,
            large_area_min=request.large_area_min,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/lands/recommendations")
def recommend_land_layout(request: LandGenerationRequest) -> dict:
    if request.plot_width is None or request.plot_length is None:
        raise HTTPException(
            status_code=422,
            detail="plot_width and plot_length are required for recommendations.",
        )
    requested_area = request.plot_width * request.plot_length
    if request.min_plot_area is not None and requested_area < request.min_plot_area:
        raise HTTPException(
            status_code=422,
            detail="Requested plot dimensions do not satisfy min_plot_area.",
        )
    if request.max_plot_area is not None and requested_area > request.max_plot_area:
        raise HTTPException(
            status_code=422,
            detail="Requested plot dimensions exceed max_plot_area.",
        )
    validation = _validate_coordinates(request.coordinates)
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else None
    )
    boundary = [(float(x), float(y)) for x, y in validation.local_coordinates]
    try:
        layout = regenerate_land_layout(
            boundary,
            request.plot_width,
            request.plot_length,
            request.road_width,
            request.setback_distance,
            land_id=request.land_id or "RECOMMENDATION_PREVIEW",
            open_space_percentage=request.open_space_percentage,
            preferred_orientation=request.preferred_orientation,
            extrusion_height=request.extrusion_height,
            building_height=request.building_height,
            requested_plot_count=request.requested_plot_count,
            land_type=request.land_type,
            government_rule_set=request.government_rule_set,
            planning_area=request.planning_area,
            minimum_plot_count=request.minimum_plot_count,
            maximum_plot_count=request.maximum_plot_count,
            planning_constraints=constraints,
        )
        if not layout["plots"]:
            raise ValueError(
                "No plots of the requested dimensions fit the land after "
                "road, setback, and open-space reservations."
            )
        document = json.loads(export_land_layout_json(boundary, layout))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    metrics = layout["optimization_metrics"]
    return {
        "classification": classify_land(validation.local_coordinates),
        "recommendation": layout["recommendation"],
        "validation": layout["validation"],
        "alternatives": {
            orientation: metrics[f"{orientation}_candidate_metrics"]
            for orientation in ("normal", "rotated")
        },
        "warnings": layout["warnings"],
        "layout": document,
    }


@app.post("/api/v1/planning/validate-layout")
def validate_layout_endpoint(request: PlanningValidationRequest) -> dict:
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else None
    )
    try:
        comparison = compare_layouts(
            request.land_boundary,
            [request.layout],
            constraints,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    report = comparison["alternatives"][0]
    return report


@app.post("/api/v1/layouts/validate-json")
def validate_generated_layout_json_endpoint(document: dict) -> dict:
    try:
        return validate_layout_json(document)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/lands/compare-layouts")
def compare_land_layouts(request: LayoutComparisonRequest) -> dict:
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else None
    )
    try:
        return compare_layouts(
            request.land_boundary,
            request.layouts,
            constraints,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/v1/planning/rule-sets")
def planning_rule_sets() -> dict[str, list[str]]:
    return {"rule_sets": available_rule_sets()}


@app.get("/api/v1/planning/rule-sets/{rule_set}")
def planning_rule_set(rule_set: str) -> dict:
    try:
        return load_rule_set(rule_set)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/v1/lands")
def list_lands() -> dict[str, list[dict]]:
    lands = []
    samples_dir = graphics_integration_module.SAMPLES_DIR
    if samples_dir.is_dir():
        for json_path in sorted(samples_dir.glob("*.json")):
            try:
                document = json.loads(json_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            land_id = document.get("land_id")
            if not isinstance(land_id, str):
                continue
            lands.append({
                "land_id": land_id,
                "name": document.get("name", "Land Parcel"),
                "land_area": document.get("land_area"),
                "total_plots": document.get("total_plots"),
                "model_download_url": f"/api/v1/lands/{land_id}/model",
                "layout_available": "plots" in document,
            })
    return {"lands": lands}


@app.get("/api/v1/lands/{land_id}")
def get_land_layout(land_id: str) -> dict:
    try:
        normalized_id = normalize_land_id(land_id)
    except InvalidLandIdError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    json_path = graphics_integration_module.SAMPLES_DIR / f"{normalized_id}.json"
    if not json_path.is_file():
        raise HTTPException(status_code=404, detail="Land layout not found.")
    try:
        document = json.loads(json_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as error:
        raise HTTPException(status_code=500, detail="Unable to read land layout.") from error
    return document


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
