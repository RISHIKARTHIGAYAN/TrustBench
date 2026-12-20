"""Pydantic schemas for OCR analysis."""

from pydantic import BaseModel


class OCRBlockSchema(BaseModel):
    text: str
    confidence: float | None = None
    bbox: list[list[float]] | None = None


class OCRAnalyzeResponse(BaseModel):
    model_name: str
    model_version: str
    full_text: str
    blocks: list[OCRBlockSchema]
    mean_confidence: float | None = None
    latency_ms: float
    limitations: str
