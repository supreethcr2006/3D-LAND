import json
import logging
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

import trimesh

from app.layout_json import validate_layout_json


logger = logging.getLogger(__name__)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
GRAPHICS_ROOT = REPOSITORY_ROOT / "graphics-3d"
GRAPHICS_SCRIPT = GRAPHICS_ROOT / "src" / "main.py"
PHASE3_GRAPHICS_SCRIPT = GRAPHICS_ROOT / "src" / "phase3_cli.py"
SAMPLES_DIR = GRAPHICS_ROOT / "samples"
OUTPUT_DIR = GRAPHICS_ROOT / "output"
LAND_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
GENERATION_TIMEOUT_SECONDS = 120


class InvalidLandIdError(ValueError):
    pass


class LandIdConflictError(Exception):
    pass


class GraphicsGenerationError(RuntimeError):
    pass


def _graphics_script_for(payload: dict[str, Any]) -> Path:
    plots = payload.get("plots")
    legacy_building_masses = (
        payload.get("building_height") is not None
        and not payload.get("buildings")
    )
    if isinstance(plots, list) and plots and not legacy_building_masses:
        return PHASE3_GRAPHICS_SCRIPT
    return GRAPHICS_SCRIPT


def normalize_land_id(land_id: str | None) -> str:
    if land_id is None:
        return uuid.uuid4().hex

    if not LAND_ID_PATTERN.fullmatch(land_id):
        raise InvalidLandIdError(
            "land_id must start with a letter or digit and contain only "
            "letters, digits, hyphens, or underscores (up to 64 characters)."
        )

    return land_id.lower()


def generate_land_artifacts(
    boundary_result: dict[str, Any],
    land_id: str | None,
    name: str,
    layout_payload: dict[str, Any] | None = None,
    extrusion_height: float = 0.5,
    building_height: float | None = None,
    samples_dir: Path | None = None,
    output_dir: Path | None = None,
) -> str:
    normalized_id = normalize_land_id(land_id)
    samples_dir = samples_dir or SAMPLES_DIR
    output_dir = output_dir or OUTPUT_DIR
    if not samples_dir.is_dir() or not output_dir.is_dir():
        raise GraphicsGenerationError(
            "The graphics samples or output directory is unavailable."
        )

    json_path = samples_dir / f"{normalized_id}.json"
    model_path = output_dir / f"{normalized_id}_model.glb"
    temporary_model_path = (
        output_dir / f".{normalized_id}_{uuid.uuid4().hex}.tmp.glb"
    )

    if model_path.exists():
        raise LandIdConflictError("A land model already exists for this land_id.")

    payload = {
        "land_id": normalized_id,
        "name": name,
        "coordinate_system": boundary_result["coordinate_system"],
        "units": boundary_result["units"],
        "boundary": boundary_result["local_coordinates"],
        "extrusion_height": extrusion_height,
        "building_height": building_height,
    }
    if layout_payload is not None:
        payload.update(layout_payload)
    validate_layout_json(payload)
    graphics_script = _graphics_script_for(payload)
    if not graphics_script.is_file():
        raise GraphicsGenerationError("The graphics module is unavailable.")

    json_created = False
    model_published = False
    succeeded = False

    try:
        try:
            with json_path.open("x", encoding="utf-8") as land_file:
                json_created = True
                json.dump(payload, land_file, ensure_ascii=False, indent=2)
        except FileExistsError as error:
            raise LandIdConflictError(
                "A land boundary already exists for this land_id."
            ) from error

        try:
            result = subprocess.run(
                [
                    sys.executable,
                    str(graphics_script),
                    "--input-json",
                    str(json_path),
                    "--output-glb",
                    str(temporary_model_path),
                ],
                check=False,
                capture_output=True,
                text=True,
                timeout=GENERATION_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired as error:
            raise GraphicsGenerationError(
                "3D model generation exceeded the time limit."
            ) from error
        except OSError as error:
            raise GraphicsGenerationError(
                "Unable to start the graphics module."
            ) from error

        if result.returncode != 0:
            logger.error(
                "Graphics generation failed for land_id=%s (exit %s): %s",
                normalized_id,
                result.returncode,
                result.stderr.strip()[:2000],
            )
            raise GraphicsGenerationError(
                "The graphics module failed to generate the 3D model."
            )

        if not temporary_model_path.is_file() or temporary_model_path.stat().st_size == 0:
            raise GraphicsGenerationError(
                "The graphics module did not produce a valid GLB file."
            )
        try:
            glb_scene = trimesh.load(
                temporary_model_path,
                file_type="glb",
                force="scene",
            )
            if not hasattr(glb_scene, "geometry") or not glb_scene.geometry:
                raise ValueError("The generated GLB contains no geometry.")
            if not hasattr(glb_scene, "bounds") or len(glb_scene.bounds) != 2:
                raise ValueError("The generated GLB has invalid bounds.")
        except (OSError, ValueError, RuntimeError) as error:
            raise GraphicsGenerationError(
                "The graphics module produced an invalid GLB model."
            ) from error

        try:
            os.link(temporary_model_path, model_path)
        except FileExistsError as error:
            raise LandIdConflictError(
                "A land model already exists for this land_id."
            ) from error
        except OSError as error:
            raise GraphicsGenerationError(
                "Unable to publish the generated 3D model."
            ) from error

        model_published = True
        temporary_model_path.unlink()
        succeeded = True
        return normalized_id
    finally:
        if temporary_model_path.exists():
            temporary_model_path.unlink()
        if not succeeded:
            if model_published and model_path.exists():
                model_path.unlink()
            if json_created and json_path.exists():
                json_path.unlink()


def get_land_model_path(land_id: str, output_dir: Path | None = None) -> Path:
    normalized_id = normalize_land_id(land_id)
    model_path = (output_dir or OUTPUT_DIR) / f"{normalized_id}_model.glb"
    if not model_path.is_file() or model_path.stat().st_size == 0:
        raise FileNotFoundError("The requested land model does not exist.")
    return model_path
