from collections.abc import Generator
from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.auth import AuthenticatedUser, get_current_user
from app.database import (
    DatabaseNotConfigured,
    apply_authenticated_database_context,
    create_session,
)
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
from app.project_schemas import (
    ProfileUpdate,
    ProjectCreate,
    ProjectListResponse,
    ProjectSummary,
    ProjectUpdate,
)
from app.storage import StorageNotConfigured, StorageOperationError, SupabaseStorage


router = APIRouter(tags=["projects"])


def _session_dependency(
    user: AuthenticatedUser = Depends(get_current_user),
) -> Generator[Session, None, None]:
    try:
        session = create_session()
    except DatabaseNotConfigured as error:
        raise HTTPException(
            status_code=503, detail="Project persistence is not configured."
        ) from error
    try:
        apply_authenticated_database_context(session, user.id, user.claims)
        yield session
    finally:
        session.close()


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
    else:
        profile.email = user.email
        if user.full_name:
            profile.full_name = user.full_name
    return profile


def _owned_project(
    session: Session, project_id: UUID, user: AuthenticatedUser
) -> Project:
    project = session.scalar(
        select(Project).where(
            Project.id == project_id,
            Project.owner_id == user.id,
        )
    )
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return project


@router.get(
    "/api/v1/auth/me",
    response_model=dict[str, Any],
    tags=["authentication"],
)
def get_profile(
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, Any]:
    profile = _sync_profile(session, user)
    session.commit()
    return {
        "id": str(profile.id),
        "email": profile.email,
        "full_name": profile.full_name,
        "profile_data": profile.profile_data,
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
    }


@router.patch(
    "/api/v1/auth/me",
    response_model=dict[str, Any],
    tags=["authentication"],
)
def update_profile(
    update: ProfileUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, Any]:
    profile = _sync_profile(session, user)
    changes = update.model_dump(exclude_unset=True)
    for field, value in changes.items():
        if value is not None:
            setattr(profile, field, value)
    session.commit()
    return {
        "id": str(profile.id),
        "email": profile.email,
        "full_name": profile.full_name,
        "profile_data": profile.profile_data,
        "created_at": profile.created_at,
        "updated_at": profile.updated_at,
    }


@router.post(
    "/api/v1/projects",
    response_model=ProjectSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    request: ProjectCreate,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> Project:
    _sync_profile(session, user)
    project = Project(
        owner_id=user.id,
        name=request.name.strip(),
        description=request.description,
        location=request.location,
        intended_land_use=request.intended_land_use,
        status="draft",
    )
    if not project.name:
        raise HTTPException(status_code=422, detail="Project name is required.")
    session.add(project)
    session.commit()
    session.refresh(project)
    return project


@router.get("/api/v1/projects", response_model=ProjectListResponse)
def list_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> ProjectListResponse:
    projects = session.scalars(
        select(Project)
        .where(Project.owner_id == user.id)
        .order_by(Project.updated_at.desc(), Project.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ProjectListResponse(projects=projects, page=page, page_size=page_size)


@router.get("/api/v1/projects/{project_id}")
def get_project(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, Any]:
    project = _owned_project(session, project_id, user)
    boundary = session.scalar(
        select(LandBoundary).where(LandBoundary.project_id == project.id)
    )
    analysis = session.scalar(
        select(LandAnalysis).where(LandAnalysis.project_id == project.id)
    )
    preferences = session.scalar(
        select(PlanningPreferences).where(
            PlanningPreferences.project_id == project.id
        )
    )
    latest = session.scalar(
        select(GeneratedLayout)
        .where(GeneratedLayout.project_id == project.id)
        .order_by(GeneratedLayout.version.desc())
        .limit(1)
    )
    return {
        "project": ProjectSummary.model_validate(project).model_dump(mode="json"),
        "boundary": (
            {
                "original_coordinates": boundary.original_coordinates,
                "source_crs": boundary.source_crs,
                "local_coordinates": boundary.local_coordinates,
                "projection_metadata": boundary.projection_metadata,
                "area": boundary.area,
                "perimeter": boundary.perimeter,
                "source": boundary.boundary_source,
            }
            if boundary
            else None
        ),
        "analysis": (
            {
                "classification": analysis.classification,
                "shape_category": analysis.shape_category,
                "is_convex": analysis.is_convex,
                "metrics": analysis.metrics,
                "explanations": analysis.explanations,
            }
            if analysis
            else None
        ),
        "planning_preferences": (
            {
                "planning_mode": preferences.planning_mode,
                "plot_width": preferences.plot_width,
                "plot_length": preferences.plot_length,
                "road_width": preferences.road_width,
                "setback_distance": preferences.setback_distance,
                "open_space_percentage": preferences.open_space_percentage,
                "preferred_orientation": preferences.preferred_orientation,
                "planning_rule_set": preferences.planning_rule_set,
                "land_type": preferences.land_type,
                "planning_area": preferences.planning_area,
                "building_preferences": preferences.building_preferences,
                "planning_constraints": preferences.planning_constraints,
            }
            if preferences
            else None
        ),
        "latest_layout": _layout_summary(latest) if latest else None,
    }


@router.patch("/api/v1/projects/{project_id}", response_model=ProjectSummary)
def update_project(
    project_id: UUID,
    update: ProjectUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> Project:
    project = _owned_project(session, project_id, user)
    for field, value in update.model_dump(exclude_unset=True).items():
        if field == "name":
            if value is None:
                raise HTTPException(
                    status_code=422, detail="Project name cannot be null."
                )
            value = value.strip()
            if not value:
                raise HTTPException(status_code=422, detail="Project name is required.")
        setattr(project, field, value)
    session.commit()
    session.refresh(project)
    return project


@router.delete("/api/v1/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> Response:
    project = _owned_project(session, project_id, user)
    assets = session.scalars(
        select(ProjectAsset).where(ProjectAsset.project_id == project.id)
    ).all()
    project.status = "deleting"
    session.commit()
    try:
        SupabaseStorage().delete([asset.object_path for asset in assets])
    except (StorageNotConfigured, StorageOperationError) as error:
        project.status = "active"
        session.commit()
        raise HTTPException(
            status_code=503, detail="Project files could not be removed."
        ) from error
    try:
        session.delete(project)
        session.commit()
    except SQLAlchemyError as error:
        session.rollback()
        retained = session.get(Project, project_id)
        if retained is not None:
            retained.status = "storage_cleanup_required"
            session.commit()
        raise HTTPException(
            status_code=503,
            detail="Project deletion needs storage cleanup recovery.",
        ) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/v1/projects/{project_id}/assets")
def list_project_assets(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, list[dict[str, Any]]]:
    project = _owned_project(session, project_id, user)
    assets = session.scalars(
        select(ProjectAsset)
        .where(
            ProjectAsset.project_id == project.id,
            ProjectAsset.generation_status == "completed",
        )
        .order_by(ProjectAsset.created_at.desc(), ProjectAsset.id)
    ).all()
    return {
        "assets": [
            {
                "id": str(asset.id),
                "layout_id": str(asset.layout_id) if asset.layout_id else None,
                "file_type": asset.file_type,
                "file_name": asset.file_name,
                "file_size": asset.file_size,
                "content_type": asset.content_type,
                "created_at": asset.created_at,
            }
            for asset in assets
        ]
    }


@router.get("/api/v1/projects/{project_id}/assets/{asset_id}/download")
def download_project_asset(
    project_id: UUID,
    asset_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> Response:
    project = _owned_project(session, project_id, user)
    asset = session.scalar(
        select(ProjectAsset).where(
            ProjectAsset.id == asset_id,
            ProjectAsset.project_id == project.id,
            ProjectAsset.generation_status == "completed",
        )
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Project asset not found.")
    try:
        content, _ = SupabaseStorage().download(asset.object_path)
    except (StorageNotConfigured, StorageOperationError) as error:
        raise HTTPException(
            status_code=503, detail="Project file is temporarily unavailable."
        ) from error
    return Response(
        content=content,
        media_type=asset.content_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(asset.file_name, safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/v1/projects/{project_id}/layouts")
def list_project_layouts(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, list[dict[str, Any]]]:
    project = _owned_project(session, project_id, user)
    layouts = session.scalars(
        select(GeneratedLayout)
        .where(GeneratedLayout.project_id == project.id)
        .order_by(GeneratedLayout.version.desc())
    ).all()
    return {"layouts": [_layout_summary(layout) for layout in layouts]}


@router.get("/api/v1/projects/{project_id}/history")
def project_layout_history(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, list[dict[str, Any]]]:
    return list_project_layouts(project_id, user, session)


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}")
def get_project_layout(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, Any]:
    project = _owned_project(session, project_id, user)
    layout = session.scalar(
        select(GeneratedLayout).where(
            GeneratedLayout.id == layout_id,
            GeneratedLayout.project_id == project.id,
        )
    )
    if layout is None:
        raise HTTPException(status_code=404, detail="Saved layout not found.")
    result = dict(layout.generation_result)
    result["model_download_url"] = (
        f"/api/v1/projects/{project.id}/layouts/{layout.id}/model"
    )
    result["project_id"] = str(project.id)
    result["layout_version"] = layout.version
    result["layout_id"] = str(layout.id)
    return result


@router.patch("/api/v1/projects/{project_id}/layouts/{layout_id}/select")
def select_project_layout(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, str]:
    project = _owned_project(session, project_id, user)
    layout = session.scalar(
        select(GeneratedLayout).where(
            GeneratedLayout.id == layout_id,
            GeneratedLayout.project_id == project.id,
            GeneratedLayout.status == "completed",
        )
    )
    if layout is None:
        raise HTTPException(status_code=404, detail="Completed layout not found.")
    project.selected_layout_id = layout.id
    session.commit()
    return {"selected_layout_id": str(layout.id)}


@router.get(
    "/api/v1/projects/{project_id}/layouts/{layout_id}/recommendations"
)
def get_layout_recommendations(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, list[dict[str, Any]]]:
    _owned_project(session, project_id, user)
    records = session.scalars(
        select(LayoutRecommendation)
        .where(
            LayoutRecommendation.project_id == project_id,
            LayoutRecommendation.layout_id == layout_id,
        )
        .order_by(LayoutRecommendation.created_at.desc())
    ).all()
    return {
        "recommendations": [
            {
                "candidate_layouts": item.candidate_layouts,
                "scores": item.scores,
                "rankings": item.rankings,
                "recommended_layout": item.recommended_layout,
                "explanations": item.explanations,
                "model_version": item.model_version,
                "model_provenance": item.model_provenance,
                "method": item.method,
                "created_at": item.created_at,
            }
            for item in records
        ]
    }


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}/validations")
def get_layout_validations(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> dict[str, list[dict[str, Any]]]:
    _owned_project(session, project_id, user)
    records = session.scalars(
        select(PlanningValidation)
        .where(
            PlanningValidation.project_id == project_id,
            PlanningValidation.layout_id == layout_id,
        )
        .order_by(PlanningValidation.created_at.desc())
    ).all()
    return {
        "validations": [
            {
                "rule_set": item.rule_set,
                "is_valid": item.is_valid,
                "passed_constraints": item.passed_constraints,
                "failed_constraints": item.failed_constraints,
                "warnings": item.warnings,
                "explanations": item.explanations,
                "rule_set_source": item.rule_set_source,
                "created_at": item.created_at,
            }
            for item in records
        ]
    }


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}/model")
def download_project_model(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
    session: Session = Depends(_session_dependency),
) -> Response:
    project = _owned_project(session, project_id, user)
    asset = session.scalar(
        select(ProjectAsset).where(
            ProjectAsset.project_id == project.id,
            ProjectAsset.layout_id == layout_id,
            ProjectAsset.file_type == "glb",
            ProjectAsset.generation_status == "completed",
        )
    )
    if asset is None:
        raise HTTPException(status_code=404, detail="Saved 3D model not found.")
    try:
        content, content_type = SupabaseStorage().download(asset.object_path)
    except (StorageNotConfigured, StorageOperationError) as error:
        raise HTTPException(
            status_code=503, detail="Saved 3D model is temporarily unavailable."
        ) from error
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{asset.file_name}"'},
    )


def _layout_summary(layout: GeneratedLayout | None) -> dict[str, Any]:
    if layout is None:
        return {}
    return {
        "id": str(layout.id),
        "version": layout.version,
        "name": layout.name,
        "status": layout.status,
        "plot_count": layout.plot_count,
        "land_area": layout.land_area,
        "buildable_area": layout.buildable_area,
        "road_area": layout.road_area,
        "open_space_area": layout.open_space_area,
        "utilization_metrics": layout.utilization_metrics,
        "created_at": layout.created_at,
    }
