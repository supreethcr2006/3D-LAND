from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, model_validator


class BoundaryRequest(BaseModel):
    coordinates: list[tuple[FiniteFloat, FiniteFloat]] = Field(
        min_length=4,
        description="At least four [longitude, latitude] pairs in EPSG:4326.",
    )
    coordinate_system: Literal["geographic", "EPSG:4326"] = Field(
        default="geographic",
        description='Only "geographic" or "EPSG:4326" is supported.',
    )
    crs: Literal["EPSG:4326"] = Field(
        default="EPSG:4326",
        description="Only EPSG:4326 is supported; projected coordinate systems are rejected.",
    )

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "coordinates": [
                        [-73.99, 40.75],
                        [-73.98, 40.75],
                        [-73.98, 40.76],
                        [-73.99, 40.76],
                        [-73.99, 40.75],
                    ],
                    "coordinate_system": "geographic",
                    "crs": "EPSG:4326",
                }
            ]
        },
    )

    @model_validator(mode="after")
    def validate_geographic_ranges(self) -> "BoundaryRequest":
        for longitude, latitude in self.coordinates:
            if not -180 <= longitude <= 180:
                raise ValueError("Longitude values must be between -180 and 180 for EPSG:4326.")
            if not -90 <= latitude <= 90:
                raise ValueError("Latitude values must be between -90 and 90 for EPSG:4326.")
        return self


class BoundaryValidationResult(BaseModel):
    area: float = Field(
        description="Land area in square metres."
    )

    perimeter: float = Field(
        description="Land perimeter in metres."
    )

    bounding_box: list[float] = Field(
        description="Local metre-based bounding box [min_x, min_y, max_x, max_y]."
    )

    coordinate_system: Literal["local_meters"] = Field(
        description="Coordinate system of the converted land boundary."
    )

    units: Literal["meters"] = Field(
        description="Measurement units."
    )

    local_coordinates: list[list[float]] = Field(
        description="Land boundary coordinates converted into local metres."
    )

    boundary: list[list[float]] = Field(
        description="Land boundary in local metres, compatible with the 3D graphics module."
    )
    projection_metadata: dict[str, Any] = Field(
        default_factory=dict,
        description="Projection and origin-offset data required to map local coordinates back to EPSG:4326.",
    )


class PlanningConstraints(BaseModel):
    minimum_plot_width: FiniteFloat | None = Field(default=None, gt=0)
    maximum_plot_width: FiniteFloat | None = Field(default=None, gt=0)
    minimum_plot_length: FiniteFloat | None = Field(default=None, gt=0)
    maximum_plot_length: FiniteFloat | None = Field(default=None, gt=0)
    minimum_plot_area: FiniteFloat | None = Field(default=None, gt=0)
    maximum_plot_area: FiniteFloat | None = Field(default=None, gt=0)
    minimum_road_width: FiniteFloat | None = Field(default=None, gt=0)
    minimum_setback_distance: FiniteFloat | None = Field(default=None, ge=0)
    minimum_buildable_area: FiniteFloat | None = Field(default=None, ge=0)
    minimum_open_space_percentage: FiniteFloat | None = Field(
        default=None, ge=0, le=100
    )
    maximum_open_space_percentage: FiniteFloat | None = Field(
        default=None, ge=0, le=100
    )
    minimum_plot_count: int | None = Field(default=None, ge=1)
    maximum_plot_count: int | None = Field(default=None, ge=1)
    require_road_access: bool | None = None
    require_connected_roads: bool | None = None
    road_access_tolerance: FiniteFloat | None = Field(default=None, ge=0)
    optimization_objective: Literal[
        "balanced_development",
        "maximum_utilization",
        "green_development",
        "premium_residential",
    ] | None = None

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def validate_constraint_ranges(self) -> "PlanningConstraints":
        for minimum, maximum in (
            (self.minimum_plot_width, self.maximum_plot_width),
            (self.minimum_plot_length, self.maximum_plot_length),
            (self.minimum_plot_area, self.maximum_plot_area),
            (
                self.minimum_open_space_percentage,
                self.maximum_open_space_percentage,
            ),
            (self.minimum_plot_count, self.maximum_plot_count),
        ):
            if minimum is not None and maximum is not None and minimum > maximum:
                raise ValueError("A minimum planning constraint exceeds its maximum.")
        return self


class LandGenerationRequest(BoundaryRequest):
    planning_mode: Literal["automatic", "professional", "boundary_only"] | None = None
    optimization_objective: Literal[
        "balanced_development",
        "maximum_utilization",
        "green_development",
        "premium_residential",
    ] = "balanced_development"
    project_id: UUID | None = Field(
        default=None,
        description="Optional authenticated project to persist this generation.",
    )
    input_method: Literal["manual", "map", "csv"] | None = None
    land_id: str | None = Field(
        default=None,
        description="Optional unique land identifier; one is generated when omitted.",
    )
    name: str = Field(
        default="Land Parcel",
        min_length=1,
        max_length=200,
        description="Display name for the land parcel.",
    )
    plot_width: FiniteFloat | None = Field(default=None, gt=0, description="Requested plot width in metres.")
    plot_length: FiniteFloat | None = Field(default=None, gt=0, description="Requested plot length in metres.")
    requested_plot_count: int | None = Field(
        default=None,
        ge=1,
        description="Optional requested maximum number of plots to generate.",
    )
    minimum_plot_count: int | None = Field(default=None, ge=1)
    maximum_plot_count: int | None = Field(default=None, ge=1)
    planning_constraints: PlanningConstraints | None = None
    land_type: str | None = Field(
        default=None,
        max_length=100,
        description="Optional land-use category such as residential.",
    )
    government_rule_set: str | None = Field(
        default=None,
        max_length=100,
        description="Optional configurable planning-rule set identifier.",
    )
    planning_area: Literal[
        "karnataka_outside_lpa",
        "bengaluru_bda_declared_lpa",
        "other_declared_lpa",
        "india_central",
        "unknown",
    ] = Field(
        default="unknown",
        description=(
            "Declared applicability area. Unknown does not apply "
            "jurisdiction-specific rules."
        ),
    )
    min_plot_area: FiniteFloat | None = Field(default=None, ge=0, description="Minimum acceptable plot area.")
    max_plot_area: FiniteFloat | None = Field(default=None, ge=0, description="Maximum acceptable plot area.")
    road_width: FiniteFloat = Field(default=4.0, gt=0, description="Internal road width in metres.")
    road_network_preference: Literal[
        "auto", "adaptive", "spine", "grid", "branching", "loop"
    ] = Field(
        default="auto",
        description="Preferred feasible internal circulation-network topology.",
    )
    setback_distance: FiniteFloat = Field(default=1.0, ge=0, description="Setback distance in metres.")
    open_space_percentage: FiniteFloat = Field(default=10.0, ge=0, le=100, description="Percentage reserved for parks or open space.")
    preferred_orientation: Literal["auto", "normal", "rotated"] = Field(
        default="auto",
        description="Preferred plot orientation.",
    )
    extrusion_height: FiniteFloat = Field(default=0.5, gt=0, description="Land base extrusion height.")
    building_height: FiniteFloat | None = Field(
        default=4.0,
        gt=0,
        description="Conceptual building massing height in metres.",
    )

    @model_validator(mode="after")
    def validate_plot_count_range(self) -> "LandGenerationRequest":
        nested_objective = (
            self.planning_constraints.optimization_objective
            if self.planning_constraints is not None
            else None
        )
        if nested_objective is not None:
            if (
                "optimization_objective" in self.model_fields_set
                and nested_objective != self.optimization_objective
            ):
                raise ValueError(
                    "Top-level and planning constraint optimization objectives must match."
                )
            self.optimization_objective = nested_objective

        minimum_counts = [
            count
            for count in (
                self.minimum_plot_count,
                (
                    self.planning_constraints.minimum_plot_count
                    if self.planning_constraints is not None
                    else None
                ),
            )
            if count is not None
        ]
        maximum_counts = [
            count
            for count in (
                self.maximum_plot_count,
                (
                    self.planning_constraints.maximum_plot_count
                    if self.planning_constraints is not None
                    else None
                ),
            )
            if count is not None
        ]
        if (
            minimum_counts
            and maximum_counts
            and max(minimum_counts) > min(maximum_counts)
        ):
            raise ValueError("minimum_plot_count must not exceed maximum_plot_count.")
        if (
            self.min_plot_area is not None
            and self.max_plot_area is not None
            and self.min_plot_area > self.max_plot_area
        ):
            raise ValueError("min_plot_area must not exceed max_plot_area.")
        return self


class PlotCategory(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    width: FiniteFloat = Field(gt=0)
    length: FiniteFloat = Field(gt=0)
    quantity: int = Field(ge=1)

    model_config = ConfigDict(extra="forbid")


class MixedPlotLayoutRequest(BoundaryRequest):
    categories: list[PlotCategory] = Field(min_length=1)
    road_width: FiniteFloat = Field(default=4.0, gt=0)
    road_network_preference: Literal[
        "auto", "adaptive", "spine", "grid", "branching", "loop"
    ] = "auto"
    setback_distance: FiniteFloat = Field(default=1.0, ge=0)
    open_space_percentage: FiniteFloat = Field(default=10.0, ge=0, le=100)
    building_height: FiniteFloat | None = Field(
        default=4.0,
        gt=0,
        description="Conceptual building massing height in metres.",
    )
    preferred_orientation: Literal["auto", "normal", "rotated"] = "auto"
    land_id: str | None = Field(default=None, max_length=100)
    project_id: UUID | None = None

    model_config = ConfigDict(extra="forbid")


class AdaptivePlotCustomizationRequest(BaseModel):
    land_boundary: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=4)
    layout: dict[str, Any]
    plot_id: str = Field(min_length=1, max_length=100)
    width: FiniteFloat = Field(gt=0)
    length: FiniteFloat = Field(gt=0)
    locked: bool = False
    project_id: UUID | None = None
    layout_id: UUID | None = None

    model_config = ConfigDict(extra="forbid")


class LandClassificationRequest(BoundaryRequest):
    relative_tolerance: FiniteFloat = Field(default=1e-3, gt=0, le=1)
    elongated_aspect_ratio: FiniteFloat = Field(default=3.0, gt=0)
    complex_vertex_threshold: int = Field(default=8, ge=4)
    small_area_max: FiniteFloat | None = Field(default=None, gt=0)
    large_area_min: FiniteFloat | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_area_thresholds(self) -> "LandClassificationRequest":
        if (
            self.small_area_max is not None
            and self.large_area_min is not None
            and self.small_area_max >= self.large_area_min
        ):
            raise ValueError("small_area_max must be less than large_area_min.")
        return self


class LayoutComparisonRequest(BaseModel):
    land_boundary: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=4)
    coordinate_system: Literal["local_meters"] = "local_meters"
    units: Literal["meters"] = "meters"
    layouts: list[dict[str, Any]] = Field(min_length=2, max_length=20)
    planning_constraints: PlanningConstraints | None = None
    project_id: UUID | None = None

    model_config = ConfigDict(extra="forbid")


class PlanningValidationRequest(BaseModel):
    land_boundary: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=4)
    coordinate_system: Literal["local_meters"] = "local_meters"
    units: Literal["meters"] = "meters"
    layout: dict[str, Any]
    planning_constraints: PlanningConstraints | None = None
    project_id: UUID | None = None
    layout_id: UUID | None = None

    model_config = ConfigDict(extra="forbid")


class LandGenerationResult(BoundaryValidationResult):
    land_id: str = Field(description="Unique identifier used for generated files.")
    name: str = Field(description="Display name for the land parcel.")
    model_download_url: str = Field(
        description="API endpoint from which the generated GLB model can be downloaded."
    )
    classification: dict[str, Any] = Field(
        description="Geometry-derived land classifications and measured shape features."
    )
    layout: dict | None = Field(
        default=None,
        description=(
            "Complete geometry layout when dimensions are supplied or automatic "
            "planning mode is explicitly selected."
        ),
    )
    project_id: UUID | None = None
    layout_version: int | None = None
    layout_id: UUID | None = None
