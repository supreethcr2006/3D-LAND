import os


APP_TITLE = "3D LAND Backend"
APP_VERSION = "0.1.0"
FRONTEND_ORIGINS = tuple(
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173").split(",")
    if origin.strip()
)
if "*" in FRONTEND_ORIGINS:
    raise ValueError("FRONTEND_ORIGINS must list explicit origins, not a wildcard.")

MAX_UPLOAD_SIZE_BYTES = int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(10 * 1024 * 1024)))

if MAX_UPLOAD_SIZE_BYTES <= 0:
    raise ValueError("MAX_UPLOAD_SIZE_BYTES must be a positive integer.")
