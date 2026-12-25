from urllib.parse import quote

import httpx

from app.config import PersistenceSettings, get_persistence_settings


class StorageNotConfigured(RuntimeError):
    pass


class StorageOperationError(RuntimeError):
    pass


class SupabaseStorage:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client

    def upload(
        self,
        object_path: str,
        content: bytes,
        content_type: str,
        *,
        upsert: bool = False,
    ) -> None:
        settings = get_persistence_settings()
        self._ensure_configured(settings)
        if len(content) > settings.max_storage_file_size_bytes:
            raise StorageOperationError("File exceeds the configured storage limit.")
        url = self._object_url(settings, object_path)
        headers = self._headers(settings)
        headers.update(
            {
                "Content-Type": content_type,
                "x-upsert": "true" if upsert else "false",
            }
        )
        response = self._request("POST", url, headers=headers, content=content)
        if response.status_code not in {200, 201}:
            raise StorageOperationError(
                f"Supabase Storage upload failed with HTTP {response.status_code}."
            )

    def download(self, object_path: str) -> tuple[bytes, str]:
        settings = get_persistence_settings()
        self._ensure_configured(settings)
        response = self._request(
            "GET",
            self._object_url(settings, object_path),
            headers=self._headers(settings),
        )
        if response.status_code != 200:
            raise StorageOperationError(
                f"Supabase Storage download failed with HTTP {response.status_code}."
            )
        return response.content, response.headers.get(
            "content-type", "application/octet-stream"
        )

    def delete(self, object_paths: list[str]) -> None:
        if not object_paths:
            return
        settings = get_persistence_settings()
        self._ensure_configured(settings)
        bucket = quote(settings.supabase_storage_bucket, safe="")
        response = self._request(
            "DELETE",
            f"{settings.supabase_url}/storage/v1/object/{bucket}",
            headers=self._headers(settings),
            json={"prefixes": object_paths},
        )
        if response.status_code not in {200, 204}:
            raise StorageOperationError(
                f"Supabase Storage cleanup failed with HTTP {response.status_code}."
            )

    @staticmethod
    def _ensure_configured(settings: PersistenceSettings) -> None:
        if not settings.has_storage_credentials or not settings.supabase_storage_bucket:
            raise StorageNotConfigured(
                "SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and "
                "SUPABASE_STORAGE_BUCKET are required for project file storage."
            )

    @staticmethod
    def _headers(settings: PersistenceSettings) -> dict[str, str]:
        return {
            "apikey": settings.supabase_service_role_key,
            "Authorization": f"Bearer {settings.supabase_service_role_key}",
        }

    @staticmethod
    def _object_url(settings: PersistenceSettings, object_path: str) -> str:
        bucket = quote(settings.supabase_storage_bucket, safe="")
        path = quote(object_path.lstrip("/"), safe="/")
        return f"{settings.supabase_url}/storage/v1/object/{bucket}/{path}"

    def _request(self, method: str, url: str, **kwargs: object) -> httpx.Response:
        try:
            if self._client is not None:
                return self._client.request(method, url, timeout=30, **kwargs)
            with httpx.Client(timeout=30, follow_redirects=False) as client:
                return client.request(method, url, **kwargs)
        except httpx.HTTPError as error:
            raise StorageOperationError("Supabase Storage is unavailable.") from error
