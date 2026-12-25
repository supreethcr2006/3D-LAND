import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Callable
from uuid import UUID, uuid4

from fastapi import HTTPException
from shapely.geometry import Polygon
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser
from app.config import get_persistence_settings
from app.database import DatabaseNotConfigured, session_scope
from app.graphics_integration import get_land_model_path
from app.land_classification import classify_land
from app.models import (
    GeneratedLayout,
    LandAnalysis,
    LandBoundary,
    LayoutRecommendation,
    PlanningPreferences,
    PlanningValidation,
    Project,
    ProjectAsset,
    UserProfile,
)
from app.schemas import (
    BoundaryValidationResult,
    LandGenerationRequest,
    LandGenerationResult,
)
from app.storage import (
    StorageNotConfigured,
    StorageOperationError,
    SupabaseStorage,
)


logger = logging.getLogger(__name__)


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
    settings = get_persistence_settings()
    if not settings.database_url:
        raise HTTPException(
            status_code=503, detail="Project database is not configured."
        )
    if not settings.has_storage_credentials:
        raise HTTPException(
            status_code=503, detail="Private project storage is not configured."
        )

    layout_id = uuid4()
    try:
        with session_scope(user.id, user.claims) as session:
            _sync_profile(session, user)
            project = _owned_project(session, project_id, user)
            _save_boundary(
                session,
                project_id,
                original_coordinates,
                validated_boundary.local_coordinates,
                validated_boundary.area,
                validated_boundary.perimeter,
                validated_boundary.projection_metadata,
                boundary_source,
            )
            _save_preferences(session, project, request)
            _save_analysis(
                session,
                project_id,
                classify_land(validated_boundary.local_coordinates),
            )
            project.name = request.name
            project.input_method = boundary_source
            next_version = (
                session.scalar(
                    select(func.max(GeneratedLayout.version)).where(
                        GeneratedLayout.project_id == project.id
                    )
                )
                or 0
            ) + 1
            layout = GeneratedLayout(
                id=layout_id,
                project_id=project.id,
                version=next_version,
                name=request.name,
                layout_json={},
                generation_result={},
                status="processing",
            )
            session.add(layout)
            project.status = "generating"
            session.commit()
            land_id = f"p{project.id.hex[:12]}v{next_version}"
    except DatabaseNotConfigured as error:
        raise HTTPException(
            status_code=503, detail="Project database is not configured."
        ) from error
    except SQLAlchemyError as error:
        logger.exception("Could not start persisted layout generation.")
        raise HTTPException(
            status_code=503, detail="Could not start project generation."
        ) from error

    storage = SupabaseStorage()
    uploaded_paths: list[str] = []
    workspace: TemporaryDirectory[str] | None = None
    try:
        workspace = TemporaryDirectory(prefix="landgen-project-")
        samples_dir = Path(workspace.name) / "samples"
        output_dir = Path(workspace.name) / "output"
        samples_dir.mkdir()
        output_dir.mkdir()
        result = generate(land_id, samples_dir, output_dir)
        model_path = get_land_model_path(result.land_id, output_dir)
        model_bytes = model_path.read_bytes()
        model_object_path = (
            f"{user.id}/{project_id}/layouts/{layout_id.hex}.glb"
        )
        storage.upload(
            model_object_path, model_bytes, "model/gltf-binary", upsert=False
        )
        uploaded_paths.append(model_object_path)

        csv_object_path: str | None = None
        if survey_csv is not None:
            csv_object_path = (
                f"{user.id}/{project_id}/uploads/{layout_id.hex}.csv"
            )
            storage.upload(
                csv_object_path,
                survey_csv,
                "text/csv; charset=utf-8",
                upsert=False,
            )
            uploaded_paths.append(csv_object_path)

        result_payload = result.model_dump(mode="json")
        result_payload["model_download_url"] = (
            f"/api/v1/projects/{project_id}/layouts/{layout_id}/model"
        )
        result_payload["project_id"] = str(project_id)
        result_payload["layout_version"] = next_version
        result_payload["layout_id"] = str(layout_id)
        layout_payload = result_payload.get("layout") or {}

        with session_scope(user.id, user.claims) as session:
            project = _owned_project(session, project_id, user)
            layout = session.get(GeneratedLayout, layout_id)
            if layout is None:
                raise SQLAlchemyError("The in-progress layout record disappeared.")
            _save_recommendation(session, project_id, layout_id, layout_payload)
            _save_validation(
                session, project_id, layout_id, layout_payload, request
            )
            layout.name = result.name
            layout.layout_json = layout_payload
            layout.generation_result = result_payload
            layout.plot_count = len(layout_payload.get("plots") or [])
            layout.land_area = float(result.area)
            layout.buildable_area = float(
                layout_payload.get("buildable_area", 0.0) or 0.0
            )
            road = layout_payload.get("road")
            layout.road_area = float(road.get("area", 0.0) or 0.0) if isinstance(
                road, dict
            ) else 0.0
            areas = layout_payload.get("common_areas") or []
            layout.open_space_area = sum(
                float(area.get("area", 0.0) or 0.0)
                for area in areas
                if isinstance(area, dict)
            )
            layout.utilization_metrics = dict(
                layout_payload.get("optimization_metrics") or {}
            )
            layout.status = "completed"
            layout.failure_reason = None
            project.status = "active"
            project.input_method = boundary_source
            project.name = result.name
            session.add(
                ProjectAsset(
                    project_id=project_id,
                    layout_id=layout_id,
                    file_type="glb",
                    file_name=Path(model_path.name).name,
                    bucket=settings.supabase_storage_bucket,
                    object_path=model_object_path,
                    file_size=len(model_bytes),
                    content_type="model/gltf-binary",
                    generation_status="completed",
                )
            )
            if csv_object_path is not None and survey_csv is not None:
                session.add(
                    ProjectAsset(
                        project_id=project_id,
                        layout_id=layout_id,
                        file_type="survey_csv",
                        file_name=f"{layout_id.hex}.csv",
                        bucket=settings.supabase_storage_bucket,
                        object_path=csv_object_path,
                        file_size=len(survey_csv),
                        content_type="text/csv; charset=utf-8",
                        generation_status="completed",
                    )
                )
            session.commit()
        return LandGenerationResult.model_validate(result_payload)
    except (
        DatabaseNotConfigured,
        HTTPException,
        StorageNotConfigured,
        StorageOperationError,
        OSError,
        SQLAlchemyError,
        ValueError,
    ) as error:
        if uploaded_paths:
            try:
                storage.delete(uploaded_paths)
            except (StorageNotConfigured, StorageOperationError):
                logger.exception(
                    "Storage cleanup failed for project_id=%s layout_id=%s",
                    project_id,
                    layout_id,
                )
        _mark_failed(project_id, layout_id, user, error)
        if isinstance(error, HTTPException):
            raise
        if isinstance(error, (StorageNotConfigured, StorageOperationError)):
            raise HTTPException(
                status_code=503, detail="Project artifacts could not be stored."
            ) from error
        if isinstance(error, (SQLAlchemyError, DatabaseNotConfigured)):
            raise HTTPException(
                status_code=503, detail="Project data could not be saved."
            ) from error
        raise
    finally:
        if workspace is not None:
            workspace.cleanup()


def save_recommendation_preview(
    project_id: UUID,
    user: AuthenticatedUser,
    response: dict[str, object],
) -> None:
    try:
        with session_scope(user.id, user.claims) as session:
            _owned_project(session, project_id, user)
            layout = session.scalar(
                select(GeneratedLayout)
                .where(
                    GeneratedLayout.project_id == project_id,
                    GeneratedLayout.status == "completed",
                )
                .order_by(GeneratedLayout.version.desc())
                .limit(1)
            )
            if layout is None:
                raise HTTPException(
                    status_code=409,
                    detail="Generate a saved layout before saving recommendations.",
                )
            recommendation = response.get("recommendation")
            alternatives = response.get("alternatives")
            automatic = response.get("automatic_planning")
            if isinstance(automatic, dict):
                ranker = automatic.get("ranker")
                ranker = ranker if isinstance(ranker, dict) else {}
                ranking = automatic.get("ranking")
                ranking = ranking if isinstance(ranking, list) else []
                scores = {
                    entry["candidate_id"]: entry["objective_score"]
                    for entry in ranking
                    if isinstance(entry, dict)
                    and isinstance(entry.get("candidate_id"), str)
                    and isinstance(entry.get("objective_score"), (int, float))
                }
                session.add(
                    LayoutRecommendation(
                        project_id=project_id,
                        layout_id=layout.id,
                        candidate_layouts=automatic,
                        scores=scores,
                        rankings=ranking,
                        recommended_layout=automatic.get(
                            "selected_candidate_id"
                        ),
                        explanations={
                            "assumptions": automatic.get("assumptions", []),
                            "limitations": ranker.get("limitations"),
                        },
                        model_version=ranker.get("model_version"),
                        model_provenance=ranker.get("training_status"),
                        method=ranker.get("method"),
                    )
                )
                session.commit()
                return
            session.add(
                LayoutRecommendation(
                    project_id=project_id,
                    layout_id=layout.id,
                    candidate_layouts=(
                        alternatives if isinstance(alternatives, dict) else {}
                    ),
                    scores=(
                        recommendation.get("candidate_scores", {})
                        if isinstance(recommendation, dict)
                        else {}
                    ),
                    rankings=(
                        recommendation.get("rankings", [])
                        if isinstance(recommendation, dict)
                        else []
                    ),
                    recommended_layout=(
                        recommendation.get("predicted_orientation")
                        if isinstance(recommendation, dict)
                        and isinstance(
                            recommendation.get("predicted_orientation"), str
                        )
                        else None
                    ),
                    explanations=(
                        {
                            key: recommendation[key]
                            for key in ("score_explanation", "fallback_reason")
                            if isinstance(recommendation, dict)
                            and key in recommendation
                        }
                    ),
                    model_version=(
                        recommendation.get("model_version")
                        if isinstance(recommendation, dict)
                        and isinstance(recommendation.get("model_version"), str)
                        else None
                    ),
                    model_provenance=(
                        recommendation.get("training_provenance")
                        if isinstance(recommendation, dict)
                        and isinstance(
                            recommendation.get("training_provenance"), str
                        )
                        else None
                    ),
                    method=(
                        recommendation.get("method")
                        if isinstance(recommendation, dict)
                        and isinstance(recommendation.get("method"), str)
                        else None
                    ),
                )
            )
            session.commit()
    except DatabaseNotConfigured as error:
        raise HTTPException(
            status_code=503, detail="Project database is not configured."
        ) from error
    except SQLAlchemyError as error:
        logger.exception("Could not persist project recommendation.")
        raise HTTPException(
            status_code=503, detail="Recommendation could not be saved."
        ) from error


def save_layout_comparison(
    project_id: UUID,
    user: AuthenticatedUser,
    comparison: dict[str, object],
) -> None:
    try:
        with session_scope(user.id, user.claims) as session:
            _owned_project(session, project_id, user)
            layout = session.scalar(
                select(GeneratedLayout)
                .where(
                    GeneratedLayout.project_id == project_id,
                    GeneratedLayout.status == "completed",
                )
                .order_by(GeneratedLayout.version.desc())
                .limit(1)
            )
            if layout is None:
                raise HTTPException(
                    status_code=409,
                    detail="Generate a saved layout before saving comparisons.",
                )
            alternatives = comparison.get("alternatives")
            rankings = comparison.get("ranking")
            reasons = comparison.get("recommendation_reasons")
            session.add(
                LayoutRecommendation(
                    project_id=project_id,
                    layout_id=layout.id,
                    candidate_layouts={
                        "alternatives": alternatives
                        if isinstance(alternatives, list)
                        else []
                    },
                    scores={
                        str(item.get("layout_id")): item.get("evaluation_score")
                        for item in alternatives
                        if isinstance(item, dict)
                        and isinstance(item.get("layout_id"), str)
                    }
                    if isinstance(alternatives, list)
                    else {},
                    rankings=rankings if isinstance(rankings, list) else [],
                    recommended_layout=(
                        comparison.get("recommended_layout_id")
                        if isinstance(comparison.get("recommended_layout_id"), str)
                        else None
                    ),
                    explanations={"recommendation_reasons": reasons}
                    if isinstance(reasons, list)
                    else {},
                    model_version=None,
                    model_provenance="deterministic_geometry_validation",
                    method="layout_comparison",
                )
            )
            session.commit()
    except DatabaseNotConfigured as error:
        raise HTTPException(
            status_code=503, detail="Project database is not configured."
        ) from error
    except SQLAlchemyError as error:
        logger.exception("Could not persist project layout comparison.")
        raise HTTPException(
            status_code=503, detail="Layout comparison could not be saved."
        ) from error


def save_planning_validation(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser,
    report: dict[str, object],
    rule_set: str | None = None,
) -> None:
    try:
        with session_scope(user.id, user.claims) as session:
            _owned_project(session, project_id, user)
            layout = session.scalar(
                select(GeneratedLayout).where(
                    GeneratedLayout.id == layout_id,
                    GeneratedLayout.project_id == project_id,
                )
            )
            if layout is None:
                raise HTTPException(status_code=404, detail="Saved layout not found.")
            session.add(
                PlanningValidation(
                    project_id=project_id,
                    layout_id=layout_id,
                    rule_set=rule_set,
                    is_valid=report.get("is_valid") is True,
                    passed_constraints=report.get("passed_rules", [])
                    if isinstance(report.get("passed_rules", []), list)
                    else [],
                    failed_constraints=report.get("errors", [])
                    if isinstance(report.get("errors", []), list)
                    else [],
                    warnings=report.get("warnings", [])
                    if isinstance(report.get("warnings", []), list)
                    else [],
                    explanations=report,
                )
            )
            session.commit()
    except DatabaseNotConfigured as error:
        raise HTTPException(
            status_code=503, detail="Project database is not configured."
        ) from error
    except SQLAlchemyError as error:
        logger.exception("Could not persist project planning validation.")
        raise HTTPException(
            status_code=503, detail="Planning validation could not be saved."
        ) from error


def _sync_profile(session: Session, user: AuthenticatedUser) -> UserProfile:
    profile = session.get(UserProfile, user.id)
    if profile is None:
        profile = UserProfile(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            profile_data=user.metadata,
        )
        session.add(profile)
        session.flush()
    return profile


def _owned_project(session: Session, project_id: UUID, user: AuthenticatedUser) -> Project:
    project = session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == user.id,
        )
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


def _save_boundary(
    session: Session,
    project_id: UUID,
    original_coordinates: list[list[float]],
    local_coordinates: list[list[float]],
    area: float,
    perimeter: float,
    projection_metadata: dict[str, object],
    source: str,
) -> None:
    from app.models import LandBoundary

    record = session.scalar(
        select(LandBoundary).where(LandBoundary.project_id == project_id)
    )
    geographic_polygon = Polygon(original_coordinates)
    local_polygon = Polygon(local_coordinates)
    if geographic_polygon.is_empty or not geographic_polygon.is_valid:
        raise ValueError("The original geographic boundary is invalid.")
    if local_polygon.is_empty or not local_polygon.is_valid:
        raise ValueError("The converted local boundary is invalid.")
    values = {
        "original_coordinates": original_coordinates,
        "source_crs": "EPSG:4326",
        "geographic_geometry": geographic_polygon.wkt,
        "local_coordinates": local_coordinates,
        "local_geometry": local_polygon.wkt,
        "projection_metadata": projection_metadata,
        "area": float(area),
        "perimeter": float(perimeter),
        "boundary_source": source,
    }
    if record is None:
        session.add(LandBoundary(project_id=project_id, **values))
    else:
        for field, value in values.items():
            setattr(record, field, value)


def _save_preferences(
    session: Session, project: Project, request: LandGenerationRequest
) -> None:
    record = session.scalar(
        select(PlanningPreferences).where(
            PlanningPreferences.project_id == project.id
        )
    )
    planning_constraints = (
        request.planning_constraints.model_dump(exclude_none=True)
        if request.planning_constraints
        else {}
    )
    planning_constraints["optimization_objective"] = (
        request.optimization_objective
    )
    values = {
        "planning_mode": request.planning_mode
        or (
            "professional"
            if request.plot_width is not None and request.plot_length is not None
            else "boundary_only"
        ),
        "plot_width": request.plot_width,
        "plot_length": request.plot_length,
        "road_width": float(request.road_width),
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
        "planning_constraints": planning_constraints,
    }
    if record is None:
        session.add(PlanningPreferences(project_id=project.id, **values))
    else:
        for field, value in values.items():
            setattr(record, field, value)


def _save_analysis(
    session: Session, project_id: UUID, classification: dict[str, object]
) -> None:
    classes = classification.get("classifications")
    features = classification.get("features")
    explanations = classification.get("explanations")
    record = session.scalar(
        select(LandAnalysis).where(LandAnalysis.project_id == project_id)
    )
    values = {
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
    if record is None:
        session.add(LandAnalysis(project_id=project_id, **values))
    else:
        for field, value in values.items():
            setattr(record, field, value)


def _save_recommendation(
    session: Session,
    project_id: UUID,
    layout_id: UUID,
    layout: dict[str, object],
) -> None:
    automatic = layout.get("automatic_planning")
    if isinstance(automatic, dict):
        ranker = automatic.get("ranker")
        ranker = ranker if isinstance(ranker, dict) else {}
        ranking = automatic.get("ranking")
        ranking = ranking if isinstance(ranking, list) else []
        scores = {
            entry["candidate_id"]: entry["objective_score"]
            for entry in ranking
            if isinstance(entry, dict)
            and isinstance(entry.get("candidate_id"), str)
            and isinstance(entry.get("objective_score"), (int, float))
        }
        session.add(
            LayoutRecommendation(
                project_id=project_id,
                layout_id=layout_id,
                candidate_layouts=automatic,
                scores=scores,
                rankings=ranking,
                recommended_layout=(
                    automatic.get("selected_candidate_id")
                    if isinstance(automatic.get("selected_candidate_id"), str)
                    else None
                ),
                explanations={
                    "assumptions": automatic.get("assumptions", []),
                    "limitations": ranker.get("limitations"),
                },
                model_version=ranker.get("model_version"),
                model_provenance=ranker.get("training_status"),
                method=ranker.get("method"),
            )
        )
        return
    recommendation = layout.get("ml_recommendation")
    if not isinstance(recommendation, dict):
        recommendation = layout.get("recommendation")
    if not isinstance(recommendation, dict):
        return
    scores = recommendation.get("candidate_scores")
    rankings = recommendation.get("rankings")
    explanation_keys = ("score_explanation", "fallback_reason", "training_limitations")
    session.add(
        LayoutRecommendation(
            project_id=project_id,
            layout_id=layout_id,
            candidate_layouts=layout.get("optimization_metrics", {})
            if isinstance(layout.get("optimization_metrics"), dict)
            else {},
            scores=scores if isinstance(scores, dict) else {},
            rankings=rankings if isinstance(rankings, list) else [],
            recommended_layout=(
                recommendation.get("predicted_orientation")
                if isinstance(recommendation.get("predicted_orientation"), str)
                else recommendation.get("orientation")
                if isinstance(recommendation.get("orientation"), str)
                else None
            ),
            explanations={
                key: recommendation[key]
                for key in explanation_keys
                if key in recommendation
            },
            model_version=(
                recommendation.get("model_version")
                if isinstance(recommendation.get("model_version"), str)
                else None
            ),
            model_provenance=(
                recommendation.get("training_provenance")
                if isinstance(recommendation.get("training_provenance"), str)
                else recommendation.get("training_status")
                if isinstance(recommendation.get("training_status"), str)
                else None
            ),
            method=(
                recommendation.get("method")
                if isinstance(recommendation.get("method"), str)
                else None
            ),
        )
    )


def _save_validation(
    session: Session,
    project_id: UUID,
    layout_id: UUID,
    layout: dict[str, object],
    request: LandGenerationRequest,
) -> None:
    validation = layout.get("validation")
    if not isinstance(validation, dict):
        return
    session.add(
        PlanningValidation(
            project_id=project_id,
            layout_id=layout_id,
            rule_set=request.government_rule_set,
            is_valid=validation.get("is_valid") is True,
            passed_constraints=validation.get("passed_rules", [])
            if isinstance(validation.get("passed_rules", []), list)
            else [],
            failed_constraints=validation.get("errors", [])
            if isinstance(validation.get("errors", []), list)
            else [],
            warnings=validation.get("warnings", [])
            if isinstance(validation.get("warnings", []), list)
            else [],
            explanations=validation,
            rule_set_source=request.planning_area,
        )
    )


def _mark_failed(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser,
    error: Exception,
) -> None:
    try:
        with session_scope(user.id, user.claims) as session:
            layout = session.get(GeneratedLayout, layout_id)
            project = session.scalar(
                select(Project).where(
                    Project.id == project_id,
                    Project.owner_id == user.id,
                )
            )
            if layout is not None:
                layout.status = "failed"
                layout.failure_reason = str(error)[:1000]
            if project is not None:
                project.status = (
                    "active"
                    if session.scalar(
                        select(GeneratedLayout.id).where(
                            GeneratedLayout.project_id == project_id,
                            GeneratedLayout.status == "completed",
                        ).limit(1)
                    )
                    else "generation_failed"
                )
            session.commit()
    except (DatabaseNotConfigured, SQLAlchemyError):
        logger.exception(
            "Could not record generation failure for project_id=%s layout_id=%s",
            project_id,
            layout_id,
        )
