from app.entities.attachment import Attachment
from app.services.cloudinary_service import CloudinaryService
from app.use_cases.ports import Repository


class AttachmentUseCase:
    def __init__(
        self,
        attachments: Repository[Attachment],
        cloudinary: CloudinaryService,
    ) -> None:
        self._attachments = attachments
        self._cloudinary = cloudinary

    async def upload(
        self,
        content: bytes,
        *,
        file_name: str,
        content_type: str,
    ) -> Attachment:
        asset = await self._cloudinary.upload(
            content,
            file_name=file_name,
            content_type=content_type,
        )
        return await self._attachments.create(
            Attachment(
                file_name=file_name,
                file_url=str(asset.secure_url),
                mime_type=content_type,
                size=asset.bytes,
                cloudinary_public_id=asset.public_id,
            )
        )
