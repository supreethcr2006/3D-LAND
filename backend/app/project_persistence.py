import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable
from uuid import UUID

from fastapi import HTTPException

from app.auth import AuthenticatedUser
from app.file_persistence import (
    FileStoreError,
    ProjectBusy,
    ProjectDataCorrupted,
    ProjectNotFound,
    repository,
)
from app.graphics_integration import get_land_model_path
from app.land_classification import classify_land
from app.schemas import (
    BoundaryValidationResult,
    LandGenerationRequest,
    LandGenerationResult,
)


logger = logging.getLogger(__name__)


def _preferences(request: LandGenerationRequest) -> dict[str, object]:
    constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints
        else {}
    )
    constraints["optimization_objective"] = request.optimization_objective
    return {
        "planning_mode": request.planning_mode
        or (
            "professional"
            if request.plot_width is not None and request.plot_length is not None
            else "boundary_only"
        ),
        "plot_width": request.plot_width,
        "plot_length": request.plot_length,
        "road_width": float(request.road_width),
        "road_network_preference": request.road_network_preference,
        "setback_distance": float(request.setback_distance),
        "open_space_percentage": float(request.open_space_percentage),
        "preferred_orientation": request.preferred_orientation,
        "planning_rule_set": request.government_rule_set,
        "land_type": request.land_type,
        "planning_area": request.planning_area,
        "building_preferences": {
            "building_height": request.building_height,
            "extrusion_height": float(request.extrusion_height),
        },
        "planning_constraints": constraints,
    }


def _analysis(classification: dict[str, object]) -> dict[str, object]:
    classes = classification.get("classifications")
    features = classification.get("features")
    explanations = classification.get("explanations")
    return {
        "classification": classes if isinstance(classes, list) else [],
        "shape_category": classes[0] if isinstance(classes, list) and classes else None,
        "is_convex": (
            features.get("is_convex")
            if isinstance(features, dict)
            and isinstance(features.get("is_convex"), bool)
            else None
        ),
        "metrics": features if isinstance(features, dict) else {},
        "explanations": explanations if isinstance(explanations, dict) else {},
    }


def generate_for_project(
    project_id: UUID,
    user: AuthenticatedUser,
    request: LandGenerationRequest,
    original_coordinates: list[list[float]],
    validated_boundary: BoundaryValidationResult,
    boundary_source: str,
    generate: Callable[[str, Path, Path], LandGenerationResult],
    survey_csv: bytes | None = None,
) -> LandGenerationResult:
    classification = classify_land(validated_boundary.local_coordinates)
    boundary = {
        "original_coordinates": original_coordinates,
        "source_crs": "EPSG:4326",
        "local_coordinates": validated_boundary.local_coordinates,
        "projection_metadata": validated_boundary.projection_metadata,
        "area": float(validated_boundary.area),
        "perimeter": float(validated_boundary.perimeter),
        "source": boundary_source,
    }
    analysis = _analysis(classification)
    preferences = _preferences(request)
    try:
        revision = repository.start_revision(
            user.id,
            project_id,
            name=request.name,
            input_method=boundary_source,
            boundary=boundary,
            analysis=analysis,
            preferences=preferences,
        )
    except ProjectNotFound as error:
        raise HTTPException(status_code=404, detail="Project not found.") from error
    except ProjectBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (FileStoreError, OSError, ProjectDataCorrupted, TimeoutError) as error:
        logger.exception("Could not start file-backed layout generation.")
        raise HTTPException(
            status_code=500, detail="Could not start project generation."
        ) from error

    revision_id = UUID(revision["id"])
    land_id = f"p{project_id.hex[:12]}v{revision['version']}"
    try:
        with TemporaryDirectory(prefix="vinyasa-project-") as workspace:
            samples_dir = Path(workspace) / "samples"
            output_dir = Path(workspace) / "output"
            samples_dir.mkdir()
            output_dir.mkdir()
            result = generate(land_id, samples_dir, output_dir)
            model_path = get_land_model_path(result.land_id, output_dir)
            model_bytes = model_path.read_bytes()
            payload = result.model_dump(mode="json")
            payload["project_id"] = str(project_id)
            payload["layout_id"] = str(revision_id)
            payload["layout_version"] = revision["version"]
            payload["model_download_url"] = (
                f"/api/v1/projects/{project_id}/layouts/{revision_id}/model"
            )
            repository.complete_revision(
                user.id,
                project_id,
                revision_id,
                result=payload,
                model_bytes=model_bytes,
                model_file_name=model_path.name,
                survey_csv=survey_csv,
                analysis=analysis,
                preferences=preferences,
            )
        return LandGenerationResult.model_validate(payload)
    except HTTPException as error:
        repository.fail_revision(user.id, project_id, revision_id, error)
        raise
    except Exception as error:
        try:
            repository.fail_revision(user.id, project_id, revision_id, error)
        except (FileStoreError, OSError, ProjectNotFound, ProjectDataCorrupted, TimeoutError):
            logger.exception(
                "Could not record generation failure for project=%s revision=%s",
                project_id,
                revision_id,
            )
        if isinstance(error, ProjectNotFound):
            raise HTTPException(status_code=404, detail="Project not found.") from error
        if isinstance(error, ProjectBusy):
            raise HTTPException(status_code=409, detail=str(error)) from error
        if isinstance(error, FileStoreError):
            raise HTTPException(
                status_code=500, detail="Project artifacts could not be saved."
            ) from error
        raise


def save_recommendation_preview(
    project_id: UUID,
    user: AuthenticatedUser,
    response: dict[str, object],
) -> None:
    try:
        repository.save_recommendation(user.id, project_id, response)
    except ProjectNotFound as error:
        raise HTTPException(status_code=404, detail="Project not found.") from error
    except ProjectBusy as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except (FileStoreError, ProjectDataCorrupted, OSError, TimeoutError) as error:
        raise HTTPException(
            status_code=500, detail="Recommendation could not be saved."
        ) from error


def save_layout_comparison(
    project_id: UUID,
    user: AuthenticatedUser,
    comparison: dict[str, object],
) -> None:
    try:
        repository.save_comparison(user.id, project_id, comparison)
    except ProjectNotFound as error:
        raise HTTPException(status_code=404, detail="Project not found.") from error
    except (FileStoreError, ProjectDataCorrupted, OSError, TimeoutError) as error:
        raise HTTPException(
            status_code=500, detail="Layout comparison could not be saved."
        ) from error


def save_planning_validation(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser,
    report: dict[str, object],
    rule_set: str | None = None,
) -> None:
    try:
        repository.save_validation(
            user.id, project_id, layout_id, report, rule_set
        )
    except ProjectNotFound as error:
        raise HTTPException(status_code=404, detail="Saved layout not found.") from error
    except (FileStoreError, ProjectDataCorrupted, OSError, TimeoutError) as error:
        raise HTTPException(
            status_code=500, detail="Planning validation could not be saved."
        ) from error
