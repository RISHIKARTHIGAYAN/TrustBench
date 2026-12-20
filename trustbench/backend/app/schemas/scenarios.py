"""Pydantic schemas for controlled scenario generation."""

from typing import Any
from pydantic import BaseModel, Field

from app.engines.scenario_engine import ScenarioType


class ScenarioPreviewResponse(BaseModel):
    scenario_id: str
    input_id: str
    scenario_type: ScenarioType
    seed: int
    params: dict[str, Any]
    output_format: str
    image_base64: str = Field(description="Base64-encoded transformed image.")
