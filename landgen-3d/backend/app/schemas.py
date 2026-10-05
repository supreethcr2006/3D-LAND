from pydantic import BaseModel, ConfigDict, Field, FiniteFloat


class BoundaryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    coordinates: list[tuple[FiniteFloat, FiniteFloat]] = Field(min_length=4)


class BoundaryValidationResult(BaseModel):
    area: float
    perimeter: float
    bounding_box: list[float]
