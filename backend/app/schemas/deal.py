from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

DealStage = Literal["lead", "qualified", "proposal", "negotiation", "won"]
DealStatus = Literal["open", "won", "lost"]


class DealCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    company: str = Field(min_length=1, max_length=255)
    value: int = Field(ge=0)
    stage: DealStage = "lead"
    owner_name: str = Field(default="Unassigned", max_length=255)
    contact: str = Field(default="Primary Contact", max_length=255)
    next_step: str = Field(
        default="Confirm next milestone and timeline with buyer.",
        max_length=1024,
    )


class DealUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    company: str | None = Field(default=None, min_length=1, max_length=255)
    value: int | None = Field(default=None, ge=0)
    stage: DealStage | None = None
    status: DealStatus | None = None
    owner_name: str | None = Field(default=None, max_length=255)
    contact: str | None = Field(default=None, max_length=255)
    next_step: str | None = Field(default=None, max_length=1024)
    activity: list[dict[str, Any]] | None = None


class DealResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    company: str
    value: int
    stage: DealStage
    status: DealStatus
    owner_name: str
    contact: str
    next_step: str
    stage_entered_at: datetime
    activity: list[dict[str, Any]] | None = None
    created_at: datetime
