from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import LatLng


class EvalActorsRequest(BaseModel):
    riders: int = Field(default=10, ge=0, le=2000)
    restaurants: int = Field(default=2, ge=0, le=1000)
    customers: int = Field(default=10, ge=0, le=2000)
    near: LatLng
    rider_capacity: int = Field(default=2, ge=1, le=10)


class EvalRiderActor(BaseModel):
    id: str
    token: str
    capacity: int


class EvalSimpleActor(BaseModel):
    id: str
    token: str


class EvalActorsResponse(BaseModel):
    riders: list[EvalRiderActor]
    restaurants: list[EvalSimpleActor]
    customers: list[EvalSimpleActor]
