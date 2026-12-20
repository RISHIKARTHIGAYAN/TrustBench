"""Pydantic schemas for benchmark experiments and comparisons."""

from typing import Any
from pydantic import BaseModel, Field


class ScenarioConfigItem(BaseModel):
    name: str | None = None
    scenario_type: str
    params: dict[str, Any] = Field(default_factory=dict)


class ExperimentRunRequest(BaseModel):
    ocr_model: str = Field(default="rapidocr")
    sample_count: int = Field(default=3, ge=1, le=25)
    seed: int = Field(default=42)
    scenarios: list[ScenarioConfigItem] | None = None
    dataset_id: str | None = None
    dataset_version: str | None = None


class ExperimentSummaryResponse(BaseModel):
    experiment_id: str
    dataset_id: str
    dataset_version: str
    ocr_model: str
    ocr_version: str
    software_version: str
    evaluation_version: str | None = None
    normalization_config: dict[str, Any] | None = None
    execution_config: dict[str, Any] | None = None
    seed: int
    created_at: str
    sample_count: int
    success_count: int
    failure_count: int
    aggregate_metrics: dict[str, Any]


class ExperimentDetailResponse(ExperimentSummaryResponse):
    scenarios: list[dict[str, Any]]
    per_scenario_metrics: dict[str, Any]


class ExperimentResultItemSchema(BaseModel):
    sample_id: str
    scenario_name: str
    scenario_params: dict[str, Any]
    success: bool
    error: str | None = None
    cer: float | None = None
    wer: float | None = None
    exact_match: bool
    field_accuracy: float | None = None
    normalized_field_accuracy: float | None = None
    field_coverage: float | None = None
    field_details: dict[str, dict[str, Any]] | None = None
    latency_ms: float | None = None
    mean_confidence: float | None = None
    quality_score: float | None = None
    quality_category: str | None = None
    extracted_text: str | None = None


class ExperimentCompareResponse(BaseModel):
    baseline_id: str
    candidate_id: str
    baseline_model: str
    candidate_model: str
    is_paired: bool = False
    paired_sample_count: int = 0
    paired_confidence_intervals: dict[str, Any] = Field(default_factory=dict)
    per_field_deltas: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    aggregate_deltas: dict[str, float | None]
    per_scenario_deltas: dict[str, dict[str, float | None]] = Field(default_factory=dict)
    baseline_aggregate: dict[str, Any]
    candidate_aggregate: dict[str, Any]
