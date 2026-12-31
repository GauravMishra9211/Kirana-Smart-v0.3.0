"""Validate product images and store them locally or in Azure Blob Storage."""
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import re

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import ContentSettings

from app.config import settings

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 20_000_000
PHOTO_NAME = re.compile(r"[0-9a-f]{32}\.jpg")


class PhotoStore:
    def __init__(self, directory: Path, config=settings, blob_container=None):
        self.directory = directory
        self._credential = None
        self._blob_service = None
        self._container = blob_container
        if config.photo_storage == "azure" and self._container is None:
            from azure.identity import DefaultAzureCredential
            from azure.storage.blob import BlobServiceClient

            self._credential = DefaultAzureCredential(
                managed_identity_client_id=config.azure_managed_identity_client_id
            )
            self._blob_service = BlobServiceClient(
                account_url=config.azure_storage_account_url,
                credential=self._credential,
            )
            self._container = self._blob_service.get_container_client(
                config.azure_storage_container
            )

    def save(self, file: UploadFile) -> str:
        data = file.file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "Photo must be 5 MB or less")
        try:
            with Image.open(BytesIO(data)) as source:
                if source.format not in {"JPEG", "PNG", "WEBP"}:
                    raise ValueError("Unsupported image format")
                if source.width * source.height > MAX_PIXELS:
                    raise ValueError("Image dimensions too large")
                image = ImageOps.exif_transpose(source).convert("RGB")
                image.thumbnail((1000, 1000))
                output = BytesIO()
                image.save(output, format="JPEG", quality=85, optimize=True)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
            raise HTTPException(
                422, "Choose a valid JPEG, PNG or WebP photo (max 20 MP)"
            ) from exc

        filename = f"{uuid4().hex}.jpg"
        image_bytes = output.getvalue()
        if self._container is not None:
            self._container.upload_blob(
                name=filename,
                data=image_bytes,
                overwrite=False,
                content_settings=ContentSettings(
                    content_type="image/jpeg",
                    cache_control="private, max-age=3600",
                ),
            )
        else:
            self.directory.mkdir(parents=True, exist_ok=True)
            path = self.directory / filename
            try:
                path.write_bytes(image_bytes)
            except Exception:
                path.unlink(missing_ok=True)
                raise
        return f"/uploads/{filename}"

    def read(self, filename: str) -> bytes:
        if PHOTO_NAME.fullmatch(filename) is None:
            raise HTTPException(404, "Photo not found")
        if self._container is None:
            try:
                return (self.directory / filename).read_bytes()
            except FileNotFoundError as exc:
                raise HTTPException(404, "Photo not found") from exc

        try:
            return self._container.download_blob(filename).readall()
        except ResourceNotFoundError as exc:
            raise HTTPException(404, "Photo not found") from exc

    def delete(self, url: str | None) -> None:
        if not url or not url.startswith("/uploads/"):
            return
        filename = url.removeprefix("/uploads/")
        if PHOTO_NAME.fullmatch(filename) is None:
            return
        if self._container is not None:
            self._container.delete_blob(filename, delete_snapshots="include")
        else:
            (self.directory / filename).unlink(missing_ok=True)

    def close(self) -> None:
        if self._blob_service is not None:
            self._blob_service.close()
        if self._credential is not None:
            self._credential.close()
