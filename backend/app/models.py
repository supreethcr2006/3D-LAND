from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from geoalchemy2 import Geometry
from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator
from geoalchemy2.elements import WKTElement


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


_JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


class PostGISPolygon(TypeDecorator[str]):
    impl = Text
    cache_ok = True

    def __init__(self, srid: int) -> None:
        super().__init__()
        self.srid = srid

    def load_dialect_impl(self, dialect: Any) -> Any:
        if dialect.name == "postgresql":
            return dialect.type_descriptor(
                Geometry("POLYGON", srid=self.srid, spatial_index=False)
            )
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: str | None, dialect: Any) -> Any:
        if value is None or dialect.name != "postgresql":
            return value
        return WKTElement(value, srid=self.srid)


_GEOGRAPHIC_POLYGON = PostGISPolygon(4326)
_LOCAL_POLYGON = PostGISPolygon(0)


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    email: Mapped[str | None] = mapped_column(String(320), unique=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    profile_data: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (
        Index("ix_projects_owner_updated", "owner_id", "updated_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    owner_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("user_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    location: Mapped[str | None] = mapped_column(String(300))
    intended_land_use: Mapped[str | None] = mapped_column(String(100))
    input_method: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(30), default="draft", nullable=False)
    selected_layout_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class LandBoundary(Base):
    __tablename__ = "land_boundaries"
    __table_args__ = (
        Index(
            "ix_land_boundaries_geographic_geometry",
            "geographic_geometry",
            postgresql_using="gist",
        ),
        Index(
            "ix_land_boundaries_local_geometry",
            "local_geometry",
            postgresql_using="gist",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    original_coordinates: Mapped[list[list[float]]] = mapped_column(
        _JSON_TYPE, nullable=False
    )
    source_crs: Mapped[str] = mapped_column(String(30), default="EPSG:4326")
    geographic_geometry: Mapped[Any] = mapped_column(
        _GEOGRAPHIC_POLYGON, nullable=False
    )
    local_coordinates: Mapped[list[list[float]]] = mapped_column(
        _JSON_TYPE, nullable=False
    )
    local_geometry: Mapped[Any] = mapped_column(_LOCAL_POLYGON, nullable=False)
    projection_metadata: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    area: Mapped[float] = mapped_column(nullable=False)
    perimeter: Mapped[float] = mapped_column(nullable=False)
    boundary_source: Mapped[str] = mapped_column(String(30), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class LandAnalysis(Base):
    __tablename__ = "land_analyses"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    classification: Mapped[list[str]] = mapped_column(_JSON_TYPE, nullable=False)
    shape_category: Mapped[str | None] = mapped_column(String(80))
    is_convex: Mapped[bool | None] = mapped_column()
    metrics: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    explanations: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class PlanningPreferences(Base):
    __tablename__ = "planning_preferences"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    planning_mode: Mapped[str] = mapped_column(String(30), default="automatic")
    plot_width: Mapped[float | None] = mapped_column()
    plot_length: Mapped[float | None] = mapped_column()
    road_width: Mapped[float] = mapped_column(default=4.0, nullable=False)
    setback_distance: Mapped[float] = mapped_column(default=1.0, nullable=False)
    open_space_percentage: Mapped[float] = mapped_column(default=10.0, nullable=False)
    preferred_orientation: Mapped[str] = mapped_column(
        String(20), default="auto", nullable=False
    )
    planning_rule_set: Mapped[str | None] = mapped_column(String(100))
    land_type: Mapped[str | None] = mapped_column(String(100))
    planning_area: Mapped[str] = mapped_column(
        String(80), default="unknown", nullable=False
    )
    building_preferences: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    planning_constraints: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )


class GeneratedLayout(Base):
    __tablename__ = "generated_layouts"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_layout_project_version"),
        CheckConstraint(
            "status IN ('processing', 'completed', 'failed')",
            name="ck_layout_generation_status",
        ),
        Index("ix_layouts_project_created", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    layout_json: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    generation_result: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, nullable=False
    )
    plot_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    land_area: Mapped[float] = mapped_column(default=0.0, nullable=False)
    buildable_area: Mapped[float] = mapped_column(default=0.0, nullable=False)
    road_area: Mapped[float] = mapped_column(default=0.0, nullable=False)
    open_space_area: Mapped[float] = mapped_column(default=0.0, nullable=False)
    utilization_metrics: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="processing", nullable=False
    )
    failure_reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class LayoutRecommendation(Base):
    __tablename__ = "layout_recommendations"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    layout_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generated_layouts.id", ondelete="CASCADE"),
        nullable=False,
    )
    candidate_layouts: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, nullable=False
    )
    scores: Mapped[dict[str, Any]] = mapped_column(_JSON_TYPE, nullable=False)
    rankings: Mapped[list[Any]] = mapped_column(_JSON_TYPE, default=list, nullable=False)
    recommended_layout: Mapped[str | None] = mapped_column(String(100))
    explanations: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    model_version: Mapped[str | None] = mapped_column(String(100))
    model_provenance: Mapped[str | None] = mapped_column(String(100))
    method: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class PlanningValidation(Base):
    __tablename__ = "planning_validations"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    layout_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("generated_layouts.id", ondelete="CASCADE"),
        nullable=False,
    )
    rule_set: Mapped[str | None] = mapped_column(String(100))
    is_valid: Mapped[bool] = mapped_column(nullable=False)
    passed_constraints: Mapped[list[Any]] = mapped_column(
        _JSON_TYPE, default=list, nullable=False
    )
    failed_constraints: Mapped[list[Any]] = mapped_column(
        _JSON_TYPE, default=list, nullable=False
    )
    warnings: Mapped[list[Any]] = mapped_column(_JSON_TYPE, default=list, nullable=False)
    explanations: Mapped[dict[str, Any]] = mapped_column(
        _JSON_TYPE, default=dict, nullable=False
    )
    rule_set_source: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )


class ProjectAsset(Base):
    __tablename__ = "project_assets"
    __table_args__ = (
        UniqueConstraint("bucket", "object_path", name="uq_project_asset_object"),
        Index("ix_project_assets_project", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    project_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
    )
    layout_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("generated_layouts.id", ondelete="SET NULL")
    )
    file_type: Mapped[str] = mapped_column(String(30), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    bucket: Mapped[str] = mapped_column(String(100), nullable=False)
    object_path: Mapped[str] = mapped_column(String(700), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(150), nullable=False)
    generation_status: Mapped[str] = mapped_column(
        String(20), default="completed", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
