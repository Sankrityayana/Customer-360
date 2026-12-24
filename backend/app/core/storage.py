import urllib.error
import urllib.request
from pathlib import Path

from app.core.errors import ApiError
from app.core.settings import get_settings


class LocalStorage:
    """Files on disk, outside the database. Fine for development and tests; a deployed
    instance has no durable disk, which is what the Supabase backend is for."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, key: str, data: bytes) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        path = self.root / key
        if not path.is_file():
            raise ApiError(404, "NOT_FOUND", "the stored file is missing")
        return path.read_bytes()


class SupabaseStorage:
    """Supabase Storage over its REST API. A private bucket, reached with the service key."""

    def __init__(self, url: str, service_key: str, bucket: str) -> None:
        self.url = url.rstrip("/")
        self.service_key = service_key
        self.bucket = bucket

    def _request(self, method: str, path: str, data: bytes | None = None) -> bytes:
        request = urllib.request.Request(
            f"{self.url}/storage/v1/{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.service_key}",
                "apikey": self.service_key,
                "Content-Type": "application/octet-stream",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(502, "STORAGE_ERROR", f"storage returned {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise ApiError(502, "STORAGE_ERROR", "storage is unreachable") from exc

    def save(self, key: str, data: bytes) -> None:
        self._request("POST", f"object/{self.bucket}/{key}", data)

    def read(self, key: str) -> bytes:
        return self._request("GET", f"object/{self.bucket}/{key}")


def get_storage():
    settings = get_settings()
    if settings.storage_backend == "supabase":
        if not settings.supabase_url or not settings.supabase_service_key:
            raise ApiError(500, "STORAGE_MISCONFIGURED", "supabase storage needs a url and a key")
        return SupabaseStorage(
            settings.supabase_url, settings.supabase_service_key, settings.storage_bucket
        )
    return LocalStorage(Path(settings.storage_dir))
