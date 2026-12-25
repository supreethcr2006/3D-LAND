from typing import Any
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from app.auth import (
    AuthenticatedUser,
    SessionAuthenticationError,
    get_current_user,
    session_store,
)
from app.file_persistence import (
    FileProjectRepository,
    FileStoreError,
    ProjectBusy,
    ProjectDataCorrupted,
    ProjectNotFound,
    repository,
)
from app.project_schemas import (
    ProfileUpdate,
    ProjectCreate,
    ProjectListResponse,
    ProjectSummary,
    ProjectUpdate,
)


router = APIRouter(tags=["projects"])


def _not_found(error: ProjectNotFound) -> HTTPException:
    return HTTPException(status_code=404, detail=str(error))


def _store_error(error: Exception) -> HTTPException:
    if isinstance(error, ProjectNotFound):
        return _not_found(error)
    if isinstance(error, ProjectBusy):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, ProjectDataCorrupted):
        return HTTPException(
            status_code=500, detail="Saved project data is corrupt and needs recovery."
        )
    if isinstance(error, TimeoutError):
        return HTTPException(
            status_code=503, detail="Project data is busy. Retry the request."
        )
    if isinstance(error, FileStoreError):
        return HTTPException(status_code=500, detail="Local project storage failed.")
    raise error


@router.get(
    "/api/v1/auth/me",
    response_model=dict[str, Any],
    tags=["authentication"],
)
def get_profile(user: AuthenticatedUser = Depends(get_current_user)) -> dict[str, Any]:
    try:
        return session_store.get_profile(user)
    except SessionAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@router.patch(
    "/api/v1/auth/me",
    response_model=dict[str, Any],
    tags=["authentication"],
)
def update_profile(
    update: ProfileUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    changes = update.model_dump(exclude_unset=True)
    try:
        return session_store.update_profile(user, changes)
    except SessionAuthenticationError as error:
        raise HTTPException(status_code=401, detail=str(error)) from error


@router.post(
    "/api/v1/projects",
    response_model=ProjectSummary,
    status_code=status.HTTP_201_CREATED,
)
def create_project(
    request: ProjectCreate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    name = request.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Project name is required.")
    try:
        return repository.create_project(
            user.id,
            name=name,
            description=request.description,
            location=request.location,
            intended_land_use=request.intended_land_use,
        )
    except (FileStoreError, OSError, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects", response_model=ProjectListResponse)
def list_projects(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=200),
    project_status: str | None = Query(default=None, alias="status", max_length=30),
    sort_by: str = Query(default="updated_at", pattern="^(name|created_at|updated_at)$"),
    descending: bool = True,
    user: AuthenticatedUser = Depends(get_current_user),
) -> ProjectListResponse:
    try:
        projects, _total = repository.list_projects(
            user.id,
            page=page,
            page_size=page_size,
            search=search,
            status=project_status,
            sort_by=sort_by,
            descending=descending,
        )
        return ProjectListResponse(projects=projects, page=page, page_size=page_size)
    except (FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects/{project_id}")
def get_project(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        return repository.get_project(user.id, project_id)
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.patch("/api/v1/projects/{project_id}", response_model=ProjectSummary)
def update_project(
    project_id: UUID,
    update: ProjectUpdate,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    changes = update.model_dump(exclude_unset=True)
    if "name" in changes:
        if changes["name"] is None:
            raise HTTPException(status_code=422, detail="Project name cannot be null.")
        changes["name"] = changes["name"].strip()
        if not changes["name"]:
            raise HTTPException(status_code=422, detail="Project name is required.")
    try:
        return repository.update_project(user.id, project_id, changes)
    except (ProjectNotFound, ProjectBusy, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.delete("/api/v1/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    try:
        repository.delete_project(user.id, project_id)
    except (ProjectNotFound, ProjectBusy, FileStoreError, ProjectDataCorrupted, TimeoutError, OSError) as error:
        raise _store_error(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/v1/projects/{project_id}/assets")
def list_project_assets(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    try:
        assets = repository.list_assets(user.id, project_id)
        return {
            "assets": [
                {
                    key: asset.get(key)
                    for key in (
                        "id",
                        "layout_id",
                        "file_type",
                        "file_name",
                        "file_size",
                        "content_type",
                        "created_at",
                    )
                }
                for asset in assets
            ]
        }
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects/{project_id}/assets/{asset_id}/download")
def download_project_asset(
    project_id: UUID,
    asset_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    try:
        asset, content = repository.get_asset(user.id, project_id, asset_id)
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error
    return Response(
        content=content,
        media_type=asset["content_type"],
        headers={
            "Content-Disposition": (
                f"attachment; filename*=UTF-8''{quote(asset['file_name'], safe='')}"
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/api/v1/projects/{project_id}/layouts")
def list_project_layouts(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    try:
        return {"layouts": repository.list_revisions(user.id, project_id)}
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects/{project_id}/history")
def project_layout_history(
    project_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    return list_project_layouts(project_id, user)


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}")
def get_project_layout(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, Any]:
    try:
        result = repository.get_revision(user.id, project_id, layout_id)
        return {
            **result,
            "model_download_url": f"/api/v1/projects/{project_id}/layouts/{layout_id}/model",
            "project_id": str(project_id),
            "layout_id": str(layout_id),
        }
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.patch("/api/v1/projects/{project_id}/layouts/{layout_id}/select")
def select_project_layout(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, str]:
    try:
        repository.select_revision(user.id, project_id, layout_id)
    except (ProjectNotFound, ProjectBusy, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error
    return {"selected_layout_id": str(layout_id)}


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}/recommendations")
def get_layout_recommendations(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    try:
        return {
            "recommendations": repository.list_recommendations(
                user.id, project_id, layout_id
            )
        }
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}/validations")
def get_layout_validations(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> dict[str, list[dict[str, Any]]]:
    try:
        return {
            "validations": repository.list_validations(user.id, project_id, layout_id)
        }
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error


@router.get("/api/v1/projects/{project_id}/layouts/{layout_id}/model")
def download_project_model(
    project_id: UUID,
    layout_id: UUID,
    user: AuthenticatedUser = Depends(get_current_user),
) -> Response:
    try:
        asset, content = repository.get_revision_asset(
            user.id, project_id, layout_id, "glb"
        )
    except (ProjectNotFound, FileStoreError, ProjectDataCorrupted, TimeoutError) as error:
        raise _store_error(error) from error
    return Response(
        content=content,
        media_type=asset["content_type"],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(asset['file_name'], safe='')}",
            "X-Content-Type-Options": "nosniff",
        },
    )
