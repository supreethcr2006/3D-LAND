from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    location: str | None = Field(default=None, max_length=300)
    intended_land_use: str | None = Field(default=None, max_length=100)

    model_config = ConfigDict(extra="forbid")


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    location: str | None = Field(default=None, max_length=300)
    intended_land_use: str | None = Field(default=None, max_length=100)

    model_config = ConfigDict(extra="forbid")


class ProjectSummary(BaseModel):
    id: UUID
    name: str
    description: str | None
    location: str | None
    intended_land_use: str | None
    input_method: str | None
    status: str
    selected_layout_id: UUID | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProjectListResponse(BaseModel):
    projects: list[ProjectSummary]
    page: int
    page_size: int


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    profile_data: dict[str, object] | None = None

    model_config = ConfigDict(extra="forbid")
