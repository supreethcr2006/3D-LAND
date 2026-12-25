import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPOSITORY_ROOT / ".env")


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


@dataclass(frozen=True)
class PersistenceSettings:
    database_url: str
    supabase_url: str
    supabase_publishable_key: str
    supabase_service_role_key: str
    supabase_jwt_secret: str
    supabase_jwt_issuer: str
    supabase_jwt_audience: str
    supabase_storage_bucket: str
    max_storage_file_size_bytes: int

    @property
    def has_storage_credentials(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_role_key)


def get_persistence_settings() -> PersistenceSettings:
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    issuer = os.getenv("SUPABASE_JWT_ISSUER", "").strip().rstrip("/")
    if not issuer and supabase_url:
        issuer = f"{supabase_url}/auth/v1"
    maximum_file_size = int(
        os.getenv("MAX_STORAGE_FILE_SIZE_BYTES", str(100 * 1024 * 1024))
    )
    if maximum_file_size <= 0:
        raise ValueError("MAX_STORAGE_FILE_SIZE_BYTES must be positive.")
    if supabase_url:
        parsed_url = urlparse(supabase_url)
        if parsed_url.scheme not in {"https", "http"} or not parsed_url.netloc:
            raise ValueError("SUPABASE_URL must be an absolute HTTP(S) URL.")
        if parsed_url.scheme == "http" and parsed_url.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise ValueError("SUPABASE_URL must use HTTPS outside local development.")
    return PersistenceSettings(
        database_url=os.getenv("DATABASE_URL", "").strip(),
        supabase_url=supabase_url,
        supabase_publishable_key=os.getenv(
            "SUPABASE_PUBLISHABLE_KEY", ""
        ).strip(),
        supabase_service_role_key=os.getenv(
            "SUPABASE_SERVICE_ROLE_KEY", ""
        ).strip(),
        supabase_jwt_secret=os.getenv("SUPABASE_JWT_SECRET", "").strip(),
        supabase_jwt_issuer=issuer,
        supabase_jwt_audience=os.getenv(
            "SUPABASE_JWT_AUDIENCE", "authenticated"
        ).strip(),
        supabase_storage_bucket=os.getenv(
            "SUPABASE_STORAGE_BUCKET", "3D LAND"
        ).strip(),
        max_storage_file_size_bytes=maximum_file_size,
    )
