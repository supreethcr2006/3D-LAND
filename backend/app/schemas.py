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
        description="Planar area in the square units of the input coordinates (square degrees for EPSG:4326)."
    )
    perimeter: float = Field(
        description="Planar perimeter in the input coordinate units (degrees for EPSG:4326)."
    )
    bounding_box: list[float] = Field(
        description="Bounding box [min_longitude, min_latitude, max_longitude, max_latitude]."
    )
