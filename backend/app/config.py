import os
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _setting(name: str, default: str) -> str:
    return os.getenv(name, default)


APP_TITLE = "VINYASA Backend"
APP_VERSION = "1.0.0"
DATA_DIR = Path(_setting("APP_DATA_DIR", str(REPOSITORY_ROOT / "data"))).expanduser().resolve()
FRONTEND_ORIGINS = tuple(
    origin.strip()
    for origin in _setting(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:5174,http://127.0.0.1:5174,"
        "http://localhost:5175,http://127.0.0.1:5175,"
        "http://localhost:3000,http://127.0.0.1:3000,"
        "http://localhost:3001,http://127.0.0.1:3001,"
        "http://localhost:8080,http://127.0.0.1:8080",
    ).split(",")
    if origin.strip()
)
if not FRONTEND_ORIGINS or "*" in FRONTEND_ORIGINS:
    raise ValueError("FRONTEND_ORIGINS must list explicit web origins.")

MAX_UPLOAD_SIZE_BYTES = int(_setting("MAX_UPLOAD_SIZE_BYTES", str(10 * 1024 * 1024)))
MAX_ASSET_SIZE_BYTES = int(_setting("MAX_ASSET_SIZE_BYTES", str(50 * 1024 * 1024)))
SESSION_ACCESS_TTL_SECONDS = int(
    _setting("SESSION_ACCESS_TTL_SECONDS", str(15 * 60))
)
SESSION_REFRESH_TTL_SECONDS = int(
    _setting("SESSION_REFRESH_TTL_SECONDS", str(30 * 24 * 60 * 60))
)
GUEST_SESSION_CREATE_LIMIT = int(_setting("GUEST_SESSION_CREATE_LIMIT", "10"))
GUEST_SESSION_CREATE_WINDOW_SECONDS = int(
    _setting("GUEST_SESSION_CREATE_WINDOW_SECONDS", "60")
)

if min(
    MAX_UPLOAD_SIZE_BYTES,
    MAX_ASSET_SIZE_BYTES,
    SESSION_ACCESS_TTL_SECONDS,
    SESSION_REFRESH_TTL_SECONDS,
    GUEST_SESSION_CREATE_LIMIT,
    GUEST_SESSION_CREATE_WINDOW_SECONDS,
) <= 0:
    raise ValueError("Upload, asset, session and rate-limit settings must be positive.")

_public_build = (REPOSITORY_ROOT / "frontend" / "build" / "web").resolve()
try:
    DATA_DIR.relative_to(_public_build)
except ValueError:
    pass
else:
    raise ValueError("APP_DATA_DIR must not be inside the public Flutter web build.")
