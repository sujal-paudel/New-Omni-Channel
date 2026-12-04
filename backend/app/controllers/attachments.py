from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from app.adapters.dependencies import get_attachment_use_case
from app.controllers.dependencies import require_current_user
from app.entities.attachment import Attachment
from app.entities.user import User
from app.use_cases.attachments import AttachmentUseCase

router = APIRouter(prefix="/attachments", tags=["attachments"])
MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("", response_model=Attachment, status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    file: Annotated[UploadFile, File()],
    use_case: Annotated[AttachmentUseCase, Depends(get_attachment_use_case)],
    _: Annotated[User, Depends(require_current_user)],
) -> Attachment:
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds the 20 MiB upload limit",
        )
    try:
        return await use_case.upload(
            content,
            file_name=file.filename or "upload",
            content_type=file.content_type or "application/octet-stream",
        )
    except ValueError as error:
        raise HTTPException(status_code=415, detail=str(error)) from error
    except RuntimeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(error),
        ) from error
