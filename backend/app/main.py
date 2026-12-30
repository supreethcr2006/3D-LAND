import logging
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app import graphics_integration as graphics_integration_module
from app.auth import AuthenticatedUser, get_optional_current_user, session_store
from app.auth_routes import router as auth_router
from app.config import APP_TITLE, APP_VERSION, FRONTEND_ORIGINS, MAX_UPLOAD_SIZE_BYTES
from app.file_persistence import FileStoreError, ProjectDataCorrupted, repository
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
    MixedPlotLayoutRequest,
    AdaptivePlotCustomizationRequest,
    LandClassificationRequest,
    LandGenerationRequest,
    LandGenerationResult,
    LayoutComparisonRequest,
    PlanningValidationRequest,
)
from app.survey_files import parse_survey_csv
from app.subdivision import (
    regenerate_land_layout,
    export_land_layout_json,
    generate_mixed_size_layout,
    customize_layout_plot,
)
from app.planning_rules import available_rule_sets, load_rule_set
from app.project_persistence import (
    generate_for_project,
    save_layout_comparison,
    save_planning_validation,
    save_recommendation_preview,
)
from app.project_routes import router as project_router
from app.automatic_planning import generate_intelligent_layouts


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    repository.initialize()
    session_store.initialize()
    yield


app = FastAPI(title=APP_TITLE, version=APP_VERSION, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(FRONTEND_ORIGINS),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.include_router(project_router)
app.include_router(auth_router)


@app.get("/")
def root() -> dict[str, str]:
    return {"message": "VINYASA backend is running."}


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "healthy"}


@app.get("/ready")
def readiness() -> dict[str, str]:
    try:
        repository.initialize()
        session_store.initialize()
    except (FileStoreError, ProjectDataCorrupted, OSError) as error:
        logger.warning(
            "File storage readiness check failed (%s).", type(error).__name__
        )
        raise HTTPException(
            status_code=503, detail="Local project storage is unavailable."
        ) from error
    return {"status": "ready", "storage": "available", "database": "not_required"}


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
    artifact_directories: tuple[Path, Path] | None = None,
) -> LandGenerationResult:
    layout_payload = None
    layout_export = None
    boundary = validation.local_coordinates
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else {}
    )
    constraints["optimization_objective"] = request.optimization_objective
    try:
        resolved_generation_id = normalize_land_id(request.land_id)
    except InvalidLandIdError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    if request.planning_mode == "boundary_only" and (
        request.plot_width is not None or request.plot_length is not None
    ):
        raise HTTPException(
            status_code=422,
            detail="Boundary-only mode cannot include plot dimensions.",
        )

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
                optimization_objective=request.optimization_objective,
                road_network_preference=request.road_network_preference,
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
    elif request.planning_mode == "automatic":
        try:
            automatic = generate_intelligent_layouts(
                [(float(x), float(y)) for x, y in boundary],
                road_width=request.road_width,
                setback_distance=request.setback_distance,
                open_space_percentage=request.open_space_percentage,
                explicit_fields=request.model_fields_set,
                planning_constraints=constraints,
                min_plot_area=request.min_plot_area,
                max_plot_area=request.max_plot_area,
                requested_plot_count=request.requested_plot_count,
                minimum_plot_count=request.minimum_plot_count,
                maximum_plot_count=request.maximum_plot_count,
                preferred_orientation=request.preferred_orientation,
                land_type=request.land_type,
                government_rule_set=request.government_rule_set,
                planning_area=request.planning_area,
                optimization_objective=request.optimization_objective,
                road_network_preference=request.road_network_preference,
                extrusion_height=request.extrusion_height,
                building_height=request.building_height,
                land_id=resolved_generation_id,
            )
            layout_export = automatic["selected_document"]
            layout_payload = layout_export
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
        except RuntimeError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error
    elif request.planning_mode == "professional":
        raise HTTPException(
            status_code=422,
            detail="Professional planning requires plot_width and plot_length.",
        )
    elif request.planning_mode == "boundary_only" and any(
        value is not None
        for value in (
            request.minimum_plot_count,
            request.maximum_plot_count,
            request.min_plot_area,
            request.max_plot_area,
            request.planning_constraints,
        )
    ):
        raise HTTPException(
            status_code=422,
            detail="Boundary-only mode cannot include subdivision constraints.",
        )
    elif request.planning_mode is None and any(
        value is not None
        for value in (
            request.minimum_plot_count,
            request.maximum_plot_count,
            request.min_plot_area,
            request.max_plot_area,
            request.planning_constraints,
        )
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Plot dimensions are required for subdivision constraints "
                "unless planning_mode='automatic'."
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
            samples_dir=artifact_directories[0] if artifact_directories else None,
            output_dir=artifact_directories[1] if artifact_directories else None,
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
        model_download_url=f"/api/v1/lands/{resolved_land_id}/model",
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
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> LandGenerationResult:
    validation = _validate_coordinates(request.coordinates)
    if request.project_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication is required to save a project layout.",
            )
        return generate_for_project(
            request.project_id,
            user,
            request,
            [[float(longitude), float(latitude)] for longitude, latitude in request.coordinates],
            validation,
            request.input_method or "manual",
            lambda land_id, samples_dir, output_dir: _generate_land_response(
                validation,
                request.model_copy(update={"land_id": land_id}),
                http_request,
                (samples_dir, output_dir),
            ),
        )
    return _generate_land_response(
        validation,
        request,
        http_request,
    )


@app.post("/api/v1/lands/upload", response_model=LandGenerationResult)
async def create_land_from_upload(
    http_request: Request,
    file: UploadFile = File(...),
    project_id: str | None = Form(default=None),
    land_id: str | None = Form(default=None),
    name: str = Form(default="Land Parcel", min_length=1, max_length=200),
    plot_width: float | None = Form(default=None),
    plot_length: float | None = Form(default=None),
    road_width: float | None = Form(default=None),
    setback_distance: float | None = Form(default=None),
    open_space_percentage: float | None = Form(default=None),
    preferred_orientation: Literal["auto", "normal", "rotated"] = Form(default="auto"),
    extrusion_height: float = Form(default=0.5),
    building_height: float | None = Form(default=4.0),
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
    planning_mode: Literal[
        "automatic", "professional", "boundary_only"
    ] | None = Form(default=None),
    optimization_objective: Literal[
        "balanced_development",
        "maximum_utilization",
        "green_development",
        "premium_residential",
    ] = Form(default="balanced_development"),
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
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
        generation_values = dict(
            coordinates=coordinates,
            project_id=project_id,
            land_id=land_id,
            name=name,
            plot_width=plot_width,
            plot_length=plot_length,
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
            planning_mode=planning_mode,
            optimization_objective=optimization_objective,
            input_method="csv",
        )
        for field_name, value in (
            ("road_width", road_width),
            ("setback_distance", setback_distance),
            ("open_space_percentage", open_space_percentage),
        ):
            if value is not None:
                generation_values[field_name] = value
        generation_request = LandGenerationRequest(**generation_values)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if generation_request.project_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication is required to save a project layout.",
            )
        await file.seek(0)
        survey_csv = await file.read(MAX_UPLOAD_SIZE_BYTES + 1)
        if len(survey_csv) > MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(
                status_code=413, detail="Survey file exceeds the upload size limit."
            )
        return await run_in_threadpool(
            generate_for_project,
            generation_request.project_id,
            user,
            generation_request,
            [[float(longitude), float(latitude)] for longitude, latitude in coordinates],
            validation,
            "csv",
            lambda resolved_id, samples_dir, output_dir: _generate_land_response(
                validation,
                generation_request.model_copy(update={"land_id": resolved_id}),
                http_request,
                (samples_dir, output_dir),
            ),
            survey_csv,
        )
    return await run_in_threadpool(
        _generate_land_response, validation, generation_request, http_request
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
def recommend_land_layout(
    request: LandGenerationRequest,
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> dict:
    if request.planning_mode == "boundary_only":
        raise HTTPException(
            status_code=422,
            detail="Boundary-only mode does not produce layout recommendations.",
        )
    if (request.plot_width is None) != (request.plot_length is None):
        raise HTTPException(
            status_code=422,
            detail="plot_width and plot_length must be provided together.",
        )
    if request.plot_width is None and request.planning_mode != "automatic":
        raise HTTPException(
            status_code=422,
            detail=(
                "Plot dimensions are required for recommendations unless "
                "planning_mode='automatic'."
            ),
        )
    validation = _validate_coordinates(request.coordinates)
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else {}
    )
    constraints["optimization_objective"] = request.optimization_objective
    boundary = [(float(x), float(y)) for x, y in validation.local_coordinates]
    try:
        automatic = None
        if request.plot_width is None:
            automatic = generate_intelligent_layouts(
                boundary,
                road_width=request.road_width,
                setback_distance=request.setback_distance,
                open_space_percentage=request.open_space_percentage,
                explicit_fields=request.model_fields_set,
                planning_constraints=constraints,
                min_plot_area=request.min_plot_area,
                max_plot_area=request.max_plot_area,
                requested_plot_count=request.requested_plot_count,
                minimum_plot_count=request.minimum_plot_count,
                maximum_plot_count=request.maximum_plot_count,
                preferred_orientation=request.preferred_orientation,
                land_type=request.land_type,
                government_rule_set=request.government_rule_set,
                planning_area=request.planning_area,
                optimization_objective=request.optimization_objective,
                road_network_preference=request.road_network_preference,
                extrusion_height=request.extrusion_height,
                building_height=request.building_height,
                land_id=request.land_id or "RECOMMENDATION_PREVIEW",
            )
            layout = automatic["selected_layout"]
            document = automatic["selected_document"]
        else:
            requested_area = request.plot_width * request.plot_length
            if request.min_plot_area is not None and requested_area < request.min_plot_area:
                raise ValueError("Requested plot dimensions do not satisfy min_plot_area.")
            if request.max_plot_area is not None and requested_area > request.max_plot_area:
                raise ValueError("Requested plot dimensions exceed max_plot_area.")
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
                optimization_objective=request.optimization_objective,
                road_network_preference=request.road_network_preference,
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
    response = {
        "classification": classify_land(validation.local_coordinates),
        "recommendation": layout["recommendation"],
        "validation": layout["validation"],
        "automatic_planning": (
            automatic["automatic_planning"] if automatic is not None else None
        ),
        "candidate_alternatives": (
            automatic["automatic_planning"]["alternatives"]
            if automatic is not None
            else []
        ),
        "alternatives": {
            orientation: metrics[f"{orientation}_candidate_metrics"]
            for orientation in ("normal", "rotated")
        },
        "warnings": layout["warnings"],
        "layout": document,
    }
    if request.project_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication is required to save recommendations.",
            )
        save_recommendation_preview(request.project_id, user, response)
    return response


@app.post("/api/v1/layouts/mixed")
def generate_mixed_layout_endpoint(
    request: MixedPlotLayoutRequest,
) -> dict:
    boundary_result = _validate_coordinates(request.coordinates)
    land_id = normalize_land_id(request.land_id)
    try:
        layout = generate_mixed_size_layout(
            [(float(x), float(y)) for x, y in boundary_result.local_coordinates],
            [category.model_dump() for category in request.categories],
            road_width=request.road_width,
            setback_distance=request.setback_distance,
            open_space_percentage=request.open_space_percentage,
            preferred_orientation=request.preferred_orientation,
            land_id=land_id,
            building_height=request.building_height,
            road_network_preference=request.road_network_preference,
        )
        document = json.loads(
            export_land_layout_json(
                [(float(x), float(y)) for x, y in boundary_result.local_coordinates],
                layout,
                land_id=land_id,
            )
        )
        model_path = generate_land_artifacts(
            boundary_result.model_dump(),
            land_id,
            "Mixed Plot Layout",
            layout_payload=document,
            extrusion_height=0.5,
            building_height=request.building_height,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except (GraphicsGenerationError, LandIdConflictError, RuntimeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "area": boundary_result.area,
        "perimeter": boundary_result.perimeter,
        "local_coordinates": boundary_result.local_coordinates,
        "land_id": land_id,
        "name": "Mixed Plot Layout",
        "model_download_url": f"/api/v1/lands/{land_id}/model",
        "classification": classify_land(boundary_result.local_coordinates),
        "layout": document,
        "project_id": str(request.project_id) if request.project_id else None,
    }


@app.post("/api/v1/layouts/adaptive/customize")
def customize_layout_endpoint(
    request: AdaptivePlotCustomizationRequest,
) -> dict:
    validate_layout_json(request.layout)
    land_boundary = [
        [float(x), float(y)] for x, y in request.land_boundary
    ]
    base_land_id = normalize_land_id(request.layout.get("land_id"))
    land_id = normalize_land_id(
        f"{base_land_id}-adaptive-{uuid4().hex[:8]}"
    )
    try:
        document = customize_layout_plot(
            [(float(x), float(y)) for x, y in request.land_boundary],
            request.layout,
            request.plot_id,
            request.width,
            request.length,
            request.locked,
        )
        boundary_result = {
            "coordinate_system": "local_meters",
            "units": "meters",
            "local_coordinates": land_boundary,
        }
        model_path = generate_land_artifacts(
            boundary_result,
            land_id,
            "Adaptive Customized Layout",
            layout_payload=document,
            extrusion_height=document.get("extrusion_height", 0.5),
            building_height=document.get("building_height"),
        )
    except (ValueError, RuntimeError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    except (GraphicsGenerationError, LandIdConflictError) as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return {
        "area": float(document["land_area"]),
        "perimeter": float(document["perimeter"]),
        "local_coordinates": land_boundary,
        "land_id": land_id,
        "name": "Adaptive Customized Layout",
        "model_download_url": f"/api/v1/lands/{land_id}/model",
        "classification": classify_land(land_boundary),
        "layout": document,
        "project_id": str(request.project_id) if request.project_id else None,
    }


@app.post("/api/v1/planning/validate-layout")
def validate_layout_endpoint(
    request: PlanningValidationRequest,
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> dict:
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
    if request.project_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication is required to save project validation.",
            )
        if request.layout_id is None:
            raise HTTPException(
                status_code=422,
                detail="layout_id is required when saving project validation.",
            )
        save_planning_validation(
            request.project_id,
            request.layout_id,
            user,
            report,
        )
    return report


@app.post("/api/v1/layouts/validate-json")
def validate_generated_layout_json_endpoint(document: dict) -> dict:
    try:
        return validate_layout_json(document)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.post("/api/v1/lands/compare-layouts")
def compare_land_layouts(
    request: LayoutComparisonRequest,
    user: AuthenticatedUser | None = Depends(get_optional_current_user),
) -> dict:
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints is not None
        else None
    )
    try:
        response = compare_layouts(
            request.land_boundary,
            request.layouts,
            constraints,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    if request.project_id is not None:
        if user is None:
            raise HTTPException(
                status_code=401,
                detail="Authentication is required to save project comparisons.",
            )
        save_layout_comparison(request.project_id, user, response)
    return response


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
