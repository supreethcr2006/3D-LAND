import errno
import hashlib
import json
import logging
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from uuid import UUID, uuid4

from app.config import DATA_DIR, MAX_ASSET_SIZE_BYTES


logger = logging.getLogger(__name__)


class ProjectNotFound(LookupError):
    pass


class ProjectDataCorrupted(RuntimeError):
    pass


class ProjectBusy(RuntimeError):
    pass


class FileStoreError(RuntimeError):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@contextmanager
def file_lock(path: Path, timeout: float = 30.0) -> Iterator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FileStoreError("A storage lock path cannot be a symbolic link.")
    with path.open("a+b") as lock_file:
        lock_file.seek(0, os.SEEK_END)
        if lock_file.tell() == 0:
            lock_file.write(b"\0")
            lock_file.flush()
        lock_file.seek(0)
        acquired = False
        deadline = time.monotonic() + timeout
        try:
            if os.name == "nt":
                import msvcrt

                while not acquired:
                    try:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
                        acquired = True
                    except OSError as error:
                        if error.errno not in {errno.EACCES, errno.EDEADLK, errno.EAGAIN}:
                            raise
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Timed out waiting for a file lock.")
                        time.sleep(0.05)
            else:
                import fcntl

                while not acquired:
                    try:
                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                        acquired = True
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            raise TimeoutError("Timed out waiting for a file lock.")
                        time.sleep(0.05)
            yield
        finally:
            if acquired:
                lock_file.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def atomic_write_bytes(path: Path, content: bytes, *, keep_backup: bool = True) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FileStoreError("Refusing to overwrite a symbolic link.")
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            logger.debug("The current platform does not support private file modes.")
        if keep_backup and path.is_file():
            backup = path.with_suffix(path.suffix + ".bak")
            backup_tmp = backup.with_suffix(backup.suffix + ".tmp")
            shutil.copyfile(path, backup_tmp)
            os.replace(backup_tmp, backup)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_write_json(path: Path, value: Any) -> None:
    content = json.dumps(
        value, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    ).encode("utf-8")
    atomic_write_bytes(path, content)


def read_json(path: Path, default: Any = None) -> Any:
    if path.is_symlink():
        raise ProjectDataCorrupted("Stored project data cannot be a symbolic link.")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        backup = path.with_suffix(path.suffix + ".bak")
        try:
            if backup.is_symlink():
                raise ProjectDataCorrupted(
                    "Stored project backup cannot be a symbolic link."
                )
            recovered = json.loads(backup.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as backup_error:
            raise ProjectDataCorrupted(
                f"Stored project data is corrupt: {path.name}."
            ) from backup_error
        atomic_write_bytes(
            path,
            json.dumps(
                recovered, ensure_ascii=False, allow_nan=False, separators=(",", ":")
            ).encode("utf-8"),
            keep_backup=False,
        )
        logger.warning("Recovered corrupt project data from its backup: %s", path.name)
        return recovered


class FileProjectRepository:
    def __init__(
        self,
        data_dir: Path | str | None = None,
        *,
        max_asset_size: int = MAX_ASSET_SIZE_BYTES,
    ) -> None:
        self.data_dir = Path(data_dir or DATA_DIR).expanduser().resolve()
        self.projects_dir = self.data_dir / "projects"
        self.locks_dir = self.data_dir / "locks"
        self.max_asset_size = max_asset_size
        if max_asset_size <= 0:
            raise ValueError("The maximum asset size must be positive.")

    def initialize(self) -> None:
        self.projects_dir.mkdir(parents=True, exist_ok=True)
        self.locks_dir.mkdir(parents=True, exist_ok=True)
        for directory in (self.data_dir, self.projects_dir, self.locks_dir):
            try:
                os.chmod(directory, 0o700)
            except OSError:
                logger.debug("The current platform does not support private directory modes.")
        probe = self.data_dir / f".write-check-{uuid4().hex}"
        try:
            atomic_write_bytes(probe, b"ready", keep_backup=False)
        finally:
            probe.unlink(missing_ok=True)

    @staticmethod
    def _uuid(value: UUID | str) -> str:
        try:
            return str(UUID(str(value)))
        except (ValueError, TypeError, AttributeError) as error:
            raise ValueError("Project and owner identifiers must be UUIDs.") from error

    def _owner_dir(self, owner_id: UUID | str) -> Path:
        return self.projects_dir / self._uuid(owner_id)

    def _project_dir(self, owner_id: UUID | str, project_id: UUID | str) -> Path:
        owner_dir = self._owner_dir(owner_id)
        project_dir = owner_dir / self._uuid(project_id)
        resolved_root = self.projects_dir.resolve()
        resolved_project = project_dir.resolve()
        if resolved_root not in resolved_project.parents:
            raise FileStoreError("Project path is outside the configured data directory.")
        if owner_dir.is_symlink() or project_dir.is_symlink():
            raise FileStoreError("Project directories cannot be symbolic links.")
        return project_dir

    def _manifest_path(self, owner_id: UUID | str, project_id: UUID | str) -> Path:
        return self._project_dir(owner_id, project_id) / "project.json"

    def _lock_path(self, owner_id: UUID | str, project_id: UUID | str) -> Path:
        return self.locks_dir / f"{self._uuid(owner_id)}-{self._uuid(project_id)}.lock"

    @staticmethod
    def _summary(manifest: dict[str, Any]) -> dict[str, Any]:
        fields = (
            "id",
            "name",
            "description",
            "location",
            "intended_land_use",
            "input_method",
            "status",
            "selected_layout_id",
            "created_at",
            "updated_at",
        )
        return {key: manifest.get(key) for key in fields}

    def _read_manifest(self, owner_id: UUID | str, project_id: UUID | str) -> dict[str, Any]:
        path = self._manifest_path(owner_id, project_id)
        manifest = read_json(path)
        if not isinstance(manifest, dict):
            raise ProjectNotFound("Project not found.")
        if manifest.get("owner_id") != self._uuid(owner_id):
            raise ProjectNotFound("Project not found.")
        return manifest

    def _write_manifest(self, owner_id: UUID | str, project_id: UUID | str, value: dict[str, Any]) -> None:
        value["updated_at"] = utc_now()
        atomic_write_json(self._manifest_path(owner_id, project_id), value)

    def create_project(
        self,
        owner_id: UUID | str,
        *,
        name: str,
        description: str | None = None,
        location: str | None = None,
        intended_land_use: str | None = None,
    ) -> dict[str, Any]:
        owner = self._uuid(owner_id)
        project_id = str(uuid4())
        project_dir = self._project_dir(owner, project_id)
        project_dir.mkdir(parents=True, exist_ok=False)
        try:
            manifest = {
                "schema_version": 1,
                "id": project_id,
                "owner_id": owner,
                "name": name.strip(),
                "description": description,
                "location": location,
                "intended_land_use": intended_land_use,
                "input_method": None,
                "status": "draft",
                "selected_layout_id": None,
                "created_at": utc_now(),
                "updated_at": utc_now(),
                "revisions": [],
                "assets": [],
                "comparisons": [],
                "profile_data": {},
            }
            atomic_write_json(project_dir / "project.json", manifest)
            return self._summary(manifest)
        except Exception:
            shutil.rmtree(project_dir, ignore_errors=True)
            raise

    def list_projects(
        self,
        owner_id: UUID | str,
        *,
        page: int = 1,
        page_size: int = 20,
        search: str | None = None,
        status: str | None = None,
        sort_by: str = "updated_at",
        descending: bool = True,
    ) -> tuple[list[dict[str, Any]], int]:
        owner_dir = self._owner_dir(owner_id)
        if owner_dir.is_symlink():
            raise FileStoreError("The owner directory cannot be a symbolic link.")
        if not owner_dir.exists():
            return [], 0
        manifests: list[dict[str, Any]] = []
        query = (search or "").strip().casefold()
        for path in owner_dir.iterdir():
            if not path.is_dir() or path.is_symlink():
                continue
            try:
                project_id = self._uuid(path.name)
            except ValueError:
                continue
            try:
                manifest = self._read_manifest(owner_id, project_id)
            except ProjectNotFound:
                continue
            if query and query not in str(manifest.get("name", "")).casefold():
                continue
            if status and manifest.get("status") != status:
                continue
            manifests.append(manifest)
        sort_field = sort_by if sort_by in {"name", "created_at", "updated_at"} else "updated_at"
        manifests.sort(
            key=lambda item: str(item.get(sort_field) or "").casefold(),
            reverse=descending,
        )
        total = len(manifests)
        start = (page - 1) * page_size
        return [self._summary(item) for item in manifests[start : start + page_size]], total

    def get_project(self, owner_id: UUID | str, project_id: UUID | str) -> dict[str, Any]:
        manifest = self._read_manifest(owner_id, project_id)
        project_dir = self._project_dir(owner_id, project_id)
        boundary = read_json(project_dir / "boundary.json")
        analysis = read_json(project_dir / "analysis.json")
        preferences = read_json(project_dir / "preferences.json")
        revisions = manifest.get("revisions", [])
        selected = next(
            (
                item
                for item in revisions
                if isinstance(item, dict)
                and item.get("id") == manifest.get("selected_layout_id")
                and item.get("status") == "completed"
            ),
            None,
        )
        latest = selected or max(
            (item for item in revisions if isinstance(item, dict)),
            key=lambda item: int(item.get("version", 0)),
            default=None,
        )
        return {
            "project": self._summary(manifest),
            "boundary": boundary,
            "analysis": analysis,
            "planning_preferences": preferences,
            "latest_layout": latest,
        }

    def get_summary(self, owner_id: UUID | str, project_id: UUID | str) -> dict[str, Any]:
        return self._summary(self._read_manifest(owner_id, project_id))

    def update_project(
        self, owner_id: UUID | str, project_id: UUID | str, changes: dict[str, Any]
    ) -> dict[str, Any]:
        with file_lock(self._lock_path(owner_id, project_id)):
            manifest = self._read_manifest(owner_id, project_id)
            manifest.update(changes)
            self._write_manifest(owner_id, project_id, manifest)
            return self._summary(manifest)

    def delete_project(self, owner_id: UUID | str, project_id: UUID | str) -> None:
        project_dir = self._project_dir(owner_id, project_id)
        lock_path = self._lock_path(owner_id, project_id)
        with file_lock(lock_path):
            manifest = self._read_manifest(owner_id, project_id)
            if manifest.get("status") == "generating":
                raise ProjectBusy("A project cannot be deleted while generation is running.")
            if project_dir.is_symlink():
                raise FileStoreError("Project directory cannot be a symbolic link.")
            shutil.rmtree(project_dir)

    def start_revision(
        self,
        owner_id: UUID | str,
        project_id: UUID | str,
        *,
        name: str,
        input_method: str,
        boundary: dict[str, Any],
        analysis: dict[str, Any],
        preferences: dict[str, Any],
    ) -> dict[str, Any]:
        with file_lock(self._lock_path(owner_id, project_id)):
            manifest = self._read_manifest(owner_id, project_id)
            if manifest.get("status") == "generating":
                raise ProjectBusy("A layout is already being generated for this project.")
            revisions = manifest.get("revisions", [])
            version = max(
                (
                    int(item.get("version", 0))
                    for item in revisions
                    if isinstance(item, dict)
                ),
                default=0,
            ) + 1
            revision_id = str(uuid4())
            revision_dir = (
                self._project_dir(owner_id, project_id)
                / "revisions"
                / revision_id
            )
            revision_dir.mkdir(parents=True, exist_ok=False)
            revision = {
                "id": revision_id,
                "version": version,
                "name": name,
                "status": "processing",
                "plot_count": 0,
                "land_area": float(boundary.get("area", 0.0)),
                "buildable_area": 0.0,
                "road_area": 0.0,
                "open_space_area": 0.0,
                "utilization_metrics": {},
                "failure_reason": None,
                "created_at": utc_now(),
            }
            try:
                atomic_write_json(revision_dir / "revision.json", revision)
                atomic_write_json(revision_dir / "boundary.json", boundary)
                atomic_write_json(revision_dir / "analysis.json", analysis)
                atomic_write_json(revision_dir / "preferences.json", preferences)
                manifest["revisions"] = [*revisions, revision]
                manifest["input_method"] = input_method
                manifest["name"] = name
                manifest["status"] = "generating"
                self._write_manifest(owner_id, project_id, manifest)
            except Exception:
                shutil.rmtree(revision_dir, ignore_errors=True)
                raise
            return revision

    def complete_revision(
        self,
        owner_id: UUID | str,
        project_id: UUID | str,
        revision_id: UUID | str,
        *,
        result: dict[str, Any],
        model_bytes: bytes,
        model_file_name: str,
        survey_csv: bytes | None,
        analysis: dict[str, Any],
        preferences: dict[str, Any],
    ) -> dict[str, Any]:
        if len(model_bytes) > self.max_asset_size:
            raise FileStoreError("Generated GLB exceeds the configured asset size limit.")
        if survey_csv is not None and len(survey_csv) > self.max_asset_size:
            raise FileStoreError("Survey file exceeds the configured asset size limit.")
        owner = self._uuid(owner_id)
        project = self._uuid(project_id)
        revision = self._uuid(revision_id)
        with file_lock(self._lock_path(owner, project)):
            manifest = self._read_manifest(owner, project)
            revision_dir = self._project_dir(owner, project) / "revisions" / revision
            revision_record = read_json(revision_dir / "revision.json")
            if not isinstance(revision_record, dict) or revision_record.get("status") != "processing":
                raise ProjectNotFound("The in-progress layout revision was not found.")
            model_path = revision_dir / "model.glb"
            atomic_write_bytes(model_path, model_bytes)
            assets = list(manifest.get("assets", []))
            model_asset = {
                "id": str(uuid4()),
                "layout_id": revision,
                "file_type": "glb",
                "file_name": Path(model_file_name).name,
                "relative_path": f"revisions/{revision}/model.glb",
                "file_size": len(model_bytes),
                "content_type": "model/gltf-binary",
                "generation_status": "completed",
                "created_at": utc_now(),
            }
            assets.append(model_asset)
            if survey_csv is not None:
                upload_dir = self._project_dir(owner, project) / "uploads"
                upload_path = upload_dir / f"{revision}.csv"
                atomic_write_bytes(upload_path, survey_csv)
                assets.append(
                    {
                        "id": str(uuid4()),
                        "layout_id": revision,
                        "file_type": "survey_csv",
                        "file_name": f"{revision}.csv",
                        "relative_path": f"uploads/{revision}.csv",
                        "file_size": len(survey_csv),
                        "content_type": "text/csv; charset=utf-8",
                        "generation_status": "completed",
                        "created_at": utc_now(),
                    }
                )
            result = dict(result)
            result["model_download_url"] = (
                f"/api/v1/projects/{project}/layouts/{revision}/model"
            )
            result["project_id"] = project
            result["layout_id"] = revision
            result["layout_version"] = revision_record["version"]
            layout = result.get("layout")
            layout = layout if isinstance(layout, dict) else {}
            plot_count = len(layout.get("plots", [])) if isinstance(layout.get("plots"), list) else 0
            road = layout.get("road")
            road_area = float(road.get("area", 0.0) or 0.0) if isinstance(road, dict) else 0.0
            common_areas = layout.get("common_areas")
            open_space_area = sum(
                float(item.get("area", 0.0) or 0.0)
                for item in common_areas
                if isinstance(item, dict)
            ) if isinstance(common_areas, list) else 0.0
            revision_record.update(
                {
                    "status": "completed",
                    "name": result.get("name", revision_record["name"]),
                    "plot_count": plot_count,
                    "land_area": float(result.get("area", 0.0)),
                    "buildable_area": float(layout.get("buildable_area", 0.0) or 0.0),
                    "road_area": road_area,
                    "open_space_area": open_space_area,
                    "utilization_metrics": dict(layout.get("optimization_metrics") or {}),
                    "failure_reason": None,
                    "completed_at": utc_now(),
                }
            )
            atomic_write_json(revision_dir / "layout.json", result)
            atomic_write_json(revision_dir / "analysis.json", analysis)
            atomic_write_json(revision_dir / "preferences.json", preferences)
            project_dir = self._project_dir(owner, project)
            atomic_write_json(project_dir / "boundary.json", read_json(revision_dir / "boundary.json"))
            atomic_write_json(project_dir / "analysis.json", analysis)
            atomic_write_json(project_dir / "preferences.json", preferences)
            atomic_write_json(revision_dir / "recommendations.json", self._recommendations(layout))
            atomic_write_json(revision_dir / "validations.json", self._validations(layout))
            atomic_write_json(revision_dir / "revision.json", revision_record)
            manifest["assets"] = assets
            manifest["revisions"] = [
                revision_record if item.get("id") == revision else item
                for item in manifest.get("revisions", [])
                if isinstance(item, dict)
            ]
            manifest["analysis"] = "analysis.json"
            manifest["preferences"] = "preferences.json"
            manifest["status"] = "active"
            manifest["selected_layout_id"] = revision
            manifest["name"] = str(result.get("name", manifest["name"]))
            self._write_manifest(owner, project, manifest)
            return revision_record

    def fail_revision(
        self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str, error: Exception
    ) -> None:
        with file_lock(self._lock_path(owner_id, project_id)):
            try:
                manifest = self._read_manifest(owner_id, project_id)
            except ProjectNotFound:
                return
            revision_dir = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id)
            record = read_json(revision_dir / "revision.json")
            if isinstance(record, dict):
                record["status"] = "failed"
                record["failure_reason"] = str(error)[:1000]
                atomic_write_json(revision_dir / "revision.json", record)
                manifest["revisions"] = [
                    record if item.get("id") == record.get("id") else item
                    for item in manifest.get("revisions", [])
                    if isinstance(item, dict)
                ]
            completed = any(
                isinstance(item, dict) and item.get("status") == "completed"
                for item in manifest.get("revisions", [])
            )
            manifest["status"] = "active" if completed else "generation_failed"
            self._write_manifest(owner_id, project_id, manifest)

    @staticmethod
    def _recommendations(layout: dict[str, Any]) -> list[dict[str, Any]]:
        automatic = layout.get("automatic_planning")
        recommendation = layout.get("ml_recommendation") or layout.get("recommendation")
        if isinstance(automatic, dict):
            ranker = automatic.get("ranker")
            ranker = ranker if isinstance(ranker, dict) else {}
            ranking = automatic.get("ranking")
            ranking = ranking if isinstance(ranking, list) else []
            scores = {
                item["candidate_id"]: item["objective_score"]
                for item in ranking
                if isinstance(item, dict)
                and isinstance(item.get("candidate_id"), str)
                and isinstance(item.get("objective_score"), (int, float))
            }
            return [{
                "candidate_layouts": automatic,
                "scores": scores,
                "rankings": ranking,
                "recommended_layout": automatic.get("selected_candidate_id"),
                "explanations": {
                    "assumptions": automatic.get("assumptions", []),
                    "limitations": ranker.get("limitations"),
                },
                "model_version": ranker.get("model_version"),
                "model_provenance": ranker.get("training_status"),
                "method": ranker.get("method"),
                "created_at": utc_now(),
            }]
        if not isinstance(recommendation, dict):
            return []
        return [{
            "candidate_layouts": layout.get("optimization_metrics", {}),
            "scores": recommendation.get("candidate_scores", {}),
            "rankings": recommendation.get("rankings", []),
            "recommended_layout": recommendation.get("predicted_orientation") or recommendation.get("orientation"),
            "explanations": {
                key: recommendation[key]
                for key in ("score_explanation", "fallback_reason", "training_limitations")
                if key in recommendation
            },
            "model_version": recommendation.get("model_version"),
            "model_provenance": recommendation.get("training_provenance") or recommendation.get("training_status"),
            "method": recommendation.get("method"),
            "created_at": utc_now(),
        }]

    @staticmethod
    def _validations(layout: dict[str, Any]) -> list[dict[str, Any]]:
        validation = layout.get("validation")
        if not isinstance(validation, dict):
            return []
        return [{
            "rule_set": validation.get("rule_set"),
            "is_valid": validation.get("is_valid") is True,
            "passed_constraints": validation.get("passed_rules", []),
            "failed_constraints": validation.get("errors", []),
            "warnings": validation.get("warnings", []),
            "explanations": validation,
            "created_at": utc_now(),
        }]

    def list_revisions(self, owner_id: UUID | str, project_id: UUID | str) -> list[dict[str, Any]]:
        manifest = self._read_manifest(owner_id, project_id)
        revisions = [item for item in manifest.get("revisions", []) if isinstance(item, dict)]
        return sorted(revisions, key=lambda item: int(item.get("version", 0)), reverse=True)

    def get_revision(self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str) -> dict[str, Any]:
        path = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id) / "layout.json"
        result = read_json(path)
        if not isinstance(result, dict):
            raise ProjectNotFound("Saved layout not found.")
        return result

    def select_revision(self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str) -> None:
        revision = self._uuid(revision_id)
        with file_lock(self._lock_path(owner_id, project_id)):
            manifest = self._read_manifest(owner_id, project_id)
            found = any(
                isinstance(item, dict)
                and item.get("id") == revision
                and item.get("status") == "completed"
                for item in manifest.get("revisions", [])
            )
            if not found:
                raise ProjectNotFound("Completed layout not found.")
            manifest["selected_layout_id"] = revision
            self._write_manifest(owner_id, project_id, manifest)

    def list_assets(self, owner_id: UUID | str, project_id: UUID | str) -> list[dict[str, Any]]:
        manifest = self._read_manifest(owner_id, project_id)
        return [
            item for item in manifest.get("assets", [])
            if isinstance(item, dict) and item.get("generation_status") == "completed"
        ]

    def get_asset(self, owner_id: UUID | str, project_id: UUID | str, asset_id: UUID | str) -> tuple[dict[str, Any], bytes]:
        asset = next(
            (
                item for item in self.list_assets(owner_id, project_id)
                if item.get("id") == self._uuid(asset_id)
            ),
            None,
        )
        if asset is None:
            raise ProjectNotFound("Project asset not found.")
        project_dir = self._project_dir(owner_id, project_id)
        relative = Path(str(asset.get("relative_path", "")))
        if relative.is_absolute() or ".." in relative.parts:
            raise ProjectDataCorrupted("Stored asset path is invalid.")
        path = project_dir / relative
        resolved = path.resolve()
        if project_dir.resolve() not in resolved.parents or path.is_symlink():
            raise ProjectDataCorrupted("Stored asset path escapes its project.")
        try:
            content = path.read_bytes()
        except OSError as error:
            raise ProjectNotFound("Project asset file is unavailable.") from error
        if len(content) > self.max_asset_size:
            raise ProjectDataCorrupted("Stored asset exceeds the configured size limit.")
        return asset, content

    def get_revision_asset(
        self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str, file_type: str
    ) -> tuple[dict[str, Any], bytes]:
        revision = self._uuid(revision_id)
        asset = next(
            (
                item for item in self.list_assets(owner_id, project_id)
                if item.get("layout_id") == revision and item.get("file_type") == file_type
            ),
            None,
        )
        if asset is None:
            raise ProjectNotFound("Saved layout asset not found.")
        return self.get_asset(owner_id, project_id, asset["id"])

    def save_profile(self, owner_id: UUID | str, profile: dict[str, Any]) -> dict[str, Any]:
        path = self.data_dir / "sessions" / "profiles" / f"{self._uuid(owner_id)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        with file_lock(self.locks_dir / f"profile-{self._uuid(owner_id)}.lock"):
            current = read_json(path, {})
            if not isinstance(current, dict):
                raise ProjectDataCorrupted("Guest profile is corrupt.")
            current.update(profile)
            current["id"] = self._uuid(owner_id)
            current.setdefault("created_at", utc_now())
            current["updated_at"] = utc_now()
            atomic_write_json(path, current)
            return current

    def get_profile(self, owner_id: UUID | str) -> dict[str, Any]:
        path = self.data_dir / "sessions" / "profiles" / f"{self._uuid(owner_id)}.json"
        result = read_json(path, {})
        return result if isinstance(result, dict) else {}

    def save_recommendation(
        self, owner_id: UUID | str, project_id: UUID | str, response: dict[str, Any]
    ) -> None:
        manifest = self._read_manifest(owner_id, project_id)
        revision_id = manifest.get("selected_layout_id")
        if not revision_id:
            revision = max(
                (item for item in manifest.get("revisions", []) if isinstance(item, dict) and item.get("status") == "completed"),
                key=lambda item: int(item.get("version", 0)),
                default=None,
            )
            revision_id = revision.get("id") if revision else None
        if not revision_id:
            raise ProjectBusy("Generate a saved layout before saving recommendations.")
        revision_dir = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id)
        with file_lock(self._lock_path(owner_id, project_id)):
            records = read_json(revision_dir / "recommendations.json", [])
            if not isinstance(records, list):
                raise ProjectDataCorrupted("Saved recommendations are corrupt.")
            records.append({
                "candidate_layouts": response.get("automatic_planning") or response.get("alternatives") or {},
                "scores": (response.get("recommendation") or {}).get("candidate_scores", {}) if isinstance(response.get("recommendation"), dict) else {},
                "rankings": (response.get("recommendation") or {}).get("rankings", []) if isinstance(response.get("recommendation"), dict) else [],
                "recommended_layout": (response.get("recommendation") or {}).get("predicted_orientation") if isinstance(response.get("recommendation"), dict) else None,
                "explanations": response.get("recommendation", {}),
                "created_at": utc_now(),
            })
            atomic_write_json(revision_dir / "recommendations.json", records)

    def save_comparison(
        self, owner_id: UUID | str, project_id: UUID | str, comparison: dict[str, Any]
    ) -> None:
        with file_lock(self._lock_path(owner_id, project_id)):
            manifest = self._read_manifest(owner_id, project_id)
            comparisons = list(manifest.get("comparisons", []))
            comparisons.append({"id": str(uuid4()), "created_at": utc_now(), **comparison})
            manifest["comparisons"] = comparisons
            self._write_manifest(owner_id, project_id, manifest)

    def save_validation(
        self,
        owner_id: UUID | str,
        project_id: UUID | str,
        revision_id: UUID | str,
        report: dict[str, Any],
        rule_set: str | None = None,
    ) -> None:
        revision_dir = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id)
        with file_lock(self._lock_path(owner_id, project_id)):
            if not isinstance(read_json(revision_dir / "revision.json"), dict):
                raise ProjectNotFound("Saved layout not found.")
            path = revision_dir / "validations.json"
            records = read_json(path, [])
            if not isinstance(records, list):
                raise ProjectDataCorrupted("Saved validations are corrupt.")
            records.append({
                "rule_set": rule_set,
                "is_valid": report.get("is_valid") is True,
                "passed_constraints": report.get("passed_rules", []),
                "failed_constraints": report.get("errors", []),
                "warnings": report.get("warnings", []),
                "explanations": report,
                "created_at": utc_now(),
            })
            atomic_write_json(path, records)

    def list_recommendations(
        self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str
    ) -> list[dict[str, Any]]:
        self._read_manifest(owner_id, project_id)
        path = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id) / "recommendations.json"
        result = read_json(path, [])
        return result if isinstance(result, list) else []

    def list_validations(
        self, owner_id: UUID | str, project_id: UUID | str, revision_id: UUID | str
    ) -> list[dict[str, Any]]:
        self._read_manifest(owner_id, project_id)
        path = self._project_dir(owner_id, project_id) / "revisions" / self._uuid(revision_id) / "validations.json"
        result = read_json(path, [])
        return result if isinstance(result, list) else []


repository = FileProjectRepository()
