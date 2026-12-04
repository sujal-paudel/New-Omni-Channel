from typing import Literal

import anyio
import cloudinary
from cloudinary import uploader
from pydantic import AnyHttpUrl, BaseModel

from app.config import Settings

UploadResource = Literal["image", "video", "raw"]


class UploadedAsset(BaseModel):
    secure_url: AnyHttpUrl
    public_id: str
    bytes: int
    format: str | None = None


class CloudinaryService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def upload(
        self,
        content: bytes,
        *,
        file_name: str,
        content_type: str,
    ) -> UploadedAsset:
        if not content:
            raise ValueError("Uploaded file must not be empty")
        resource_type = self._resource_type(content_type)
        if (
            self._settings.cloudinary_cloud_name is None
            or self._settings.cloudinary_api_key is None
            or self._settings.cloudinary_api_secret is None
        ):
            raise RuntimeError(
                "CLOUDINARY_CLOUD_NAME, CLOUDINARY_API_KEY, and "
                "CLOUDINARY_API_SECRET must be configured"
            )
        cloudinary.config(
            cloud_name=self._settings.cloudinary_cloud_name,
            api_key=self._settings.cloudinary_api_key,
            api_secret=self._settings.cloudinary_api_secret.get_secret_value(),
            secure=True,
        )
        return await anyio.to_thread.run_sync(
            self._upload_sync, content, resource_type
        )

    @staticmethod
    def _resource_type(content_type: str) -> UploadResource:
        if content_type in {"image/jpeg", "image/png", "image/webp", "image/gif"}:
            return "image"
        if content_type in {"video/mp4", "video/webm", "video/quicktime"}:
            return "video"
        if content_type in {
            "application/pdf",
            "text/plain",
            "application/zip",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        }:
            return "raw"
        raise ValueError(f"Unsupported upload content type: {content_type}")

    @staticmethod
    def _upload_sync(
        content: bytes, resource_type: UploadResource
    ) -> UploadedAsset:
        result = uploader.upload(
            content,
            folder="omni-channel",
            resource_type=resource_type,
            use_filename=False,
            unique_filename=True,
            overwrite=False,
        )
        return UploadedAsset.model_validate(result)