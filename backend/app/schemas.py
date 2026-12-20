from typing import Literal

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


class LandGenerationRequest(BoundaryRequest):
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
    plot_width: float | None = Field(default=None, gt=0, description="Requested plot width in metres.")
    plot_length: float | None = Field(default=None, gt=0, description="Requested plot length in metres.")
    requested_plot_count: int | None = Field(
        default=None,
        ge=1,
        description="Optional requested maximum number of plots to generate.",
    )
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
    min_plot_area: float | None = Field(default=None, ge=0, description="Minimum acceptable plot area.")
    max_plot_area: float | None = Field(default=None, ge=0, description="Maximum acceptable plot area.")
    road_width: float = Field(default=4.0, gt=0, description="Internal road width in metres.")
    setback_distance: float = Field(default=1.0, ge=0, description="Setback distance in metres.")
    open_space_percentage: float = Field(default=10.0, ge=0, le=100, description="Percentage reserved for parks or open space.")
    preferred_orientation: Literal["auto", "normal", "rotated"] = Field(
        default="auto",
        description="Preferred plot orientation.",
    )
    extrusion_height: float = Field(default=0.5, gt=0, description="Land base extrusion height.")
    building_height: float | None = Field(default=None, gt=0, description="Optional building/plot extrusion height.")


class LandGenerationResult(BoundaryValidationResult):
    land_id: str = Field(description="Unique identifier used for generated files.")
    name: str = Field(description="Display name for the land parcel.")
    model_download_url: str = Field(
        description="API endpoint from which the generated GLB model can be downloaded."
    )
    layout: dict | None = Field(
        default=None,
        description="Complete geometry layout when subdivision parameters are supplied.",
    )
