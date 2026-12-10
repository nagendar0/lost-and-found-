"""Object storage port and adapters (InMemory and Google Cloud Storage)."""

import asyncio
from typing import Protocol


class ImageStorage(Protocol):
    """Port for storing and retrieving sanitized item images."""

    async def upload_image(
        self, path: str, data: bytes, content_type: str = "image/jpeg"
    ) -> None: ...

    async def download_image(self, path: str) -> bytes | None: ...


class InMemoryImageStorage:
    """In-memory image storage for offline tests and local development."""

    def __init__(self) -> None:
        self._blobs: dict[str, bytes] = {}

    async def upload_image(self, path: str, data: bytes, content_type: str = "image/jpeg") -> None:
        self._blobs[path] = data

    async def download_image(self, path: str) -> bytes | None:
        return self._blobs.get(path)


class GCSImageStorage:
    """Private Google Cloud Storage bucket adapter using ADC."""

    def __init__(self, bucket_name: str) -> None:
        from google.cloud import storage  # type: ignore[attr-defined]

        self._client = storage.Client()
        self._bucket = self._client.bucket(bucket_name)

    async def upload_image(self, path: str, data: bytes, content_type: str = "image/jpeg") -> None:
        blob = self._bucket.blob(path)
        await asyncio.to_thread(blob.upload_from_string, data, content_type=content_type)

    async def download_image(self, path: str) -> bytes | None:
        blob = self._bucket.blob(path)
        exists = await asyncio.to_thread(blob.exists)
        if not exists:
            return None
        result: bytes = await asyncio.to_thread(blob.download_as_bytes)
        return result
