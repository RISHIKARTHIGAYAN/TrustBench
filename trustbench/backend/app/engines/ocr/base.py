"""OCR adapter base classes and normalized output structures."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any
import numpy as np


@dataclass(frozen=True)
class OCRBlock:
    """Single detected text region."""

    text: str
    confidence: float | None = None
    bbox: list[list[float]] | None = None


@dataclass(frozen=True)
class OCRResult:
    """Normalized output from any OCR adapter."""

    model_name: str
    model_version: str
    full_text: str
    blocks: list[OCRBlock] = field(default_factory=list)
    mean_confidence: float | None = None
    latency_ms: float = 0.0
    success: bool = True
    error: str | None = None
    extracted_fields: dict[str, str] | None = None
    field_classifications: dict[str, dict[str, Any]] | None = None


class OCRAdapter(ABC):
    """Abstract base class for pluggable OCR engines."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Unique identifier for the OCR model."""

    @property
    @abstractmethod
    def model_version(self) -> str:
        """Version string of the underlying OCR package/model."""

    @abstractmethod
    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        """Run OCR on an OpenCV BGR image array and return normalized OCRResult."""
