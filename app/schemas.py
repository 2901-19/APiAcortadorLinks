from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.service import validate_url


class LinkCreate(BaseModel):
    target_url: str
    expires_at: datetime | None = None

    @field_validator("target_url")
    @classmethod
    def _validate_target_url(cls, value: str) -> str:
        return validate_url(value)


class LinkResponse(BaseModel):
    code: str
    short_url: str
    target_url: str
    created_at: datetime
    expires_at: datetime | None


class LinkInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    target_url: str
    click_count: int
    created_at: datetime
    expires_at: datetime | None
