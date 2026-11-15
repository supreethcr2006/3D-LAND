from typing import Literal

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PolygonGeometry(StrictModel):
    type: Literal["Polygon"]
    coordinates: list[list[tuple[float, float]]]


class BoundaryValidationRequest(StrictModel):
    parcel_id: str
    coordinate_system: Literal["LOCAL_METERS"]
    geometry: PolygonGeometry


class BoundaryValidationResponse(StrictModel):
    parcel_id: str
    valid: bool
    area_sqm: float
    perimeter_m: float
    bounding_box: list[float]
    coordinate_system: Literal["LOCAL_METERS"]
    message: str