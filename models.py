from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Role = Literal["requester", "support"]
Status = Literal["open", "in_progress", "closed"]
DisplayName = Annotated[str, Field(strict=True, min_length=1, max_length=80)]
Title = Annotated[str, Field(strict=True, min_length=1, max_length=160)]
Description = Annotated[str, Field(strict=True, min_length=1, max_length=5000)]


class InputModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    @field_validator("*", mode="after", check_fields=False)
    @classmethod
    def validate_text(cls, value):
        if isinstance(value, str):
            if not value.strip():
                raise ValueError("Text must not be blank")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError("Text must contain valid Unicode") from None
        return value


class Credentials(InputModel):
    login: Annotated[str, Field(strict=True, min_length=1, max_length=80)]
    password: Annotated[str, Field(strict=True, min_length=1, max_length=1024)]


class ProfileFields(InputModel):
    display_name: DisplayName


class UserProfile(ProfileFields):
    id: int
    login: str
    role: Role


class TicketCreate(InputModel):
    title: Title
    description: Description


class TicketUpdate(InputModel):
    title: Title | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def require_changes(self):
        if not self.model_fields_set or any(getattr(self, key) is None for key in self.model_fields_set):
            raise ValueError("Provide title or description")
        return self


class CommentCreate(InputModel):
    body: Annotated[str, Field(strict=True, min_length=1, max_length=3000)]


class StatusUpdate(InputModel):
    status: Status
