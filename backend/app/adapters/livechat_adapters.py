from typing import Literal

from pydantic import BaseModel, model_validator


class WidgetEvent(BaseModel):
    event: Literal["message", "typing"]
    content: str | None = None
    is_typing: bool | None = None

    @model_validator(mode="after")
    def validate_event(self) -> "WidgetEvent":
        if self.event == "message" and not (self.content and self.content.strip()):
            raise ValueError("Message events require non-empty content")
        if self.event == "typing" and self.is_typing is None:
            raise ValueError("Typing events require is_typing")
        return self