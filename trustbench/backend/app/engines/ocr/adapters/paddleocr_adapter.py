"""PaddleOCR adapter implementation."""

from importlib.metadata import PackageNotFoundError, version
import time
from typing import Any

import numpy as np

from app.engines.ocr.base import OCRAdapter, OCRBlock, OCRResult
from app.engines.ocr_extraction import extract_all_fields


class PaddleOCRAdapter(OCRAdapter):
    """OCR adapter backed by PaddleOCR (CPU baseline, optional GPU)."""

    def __init__(self, *, lang: str = "en", use_gpu: bool = False) -> None:
        self.lang = lang
        self.use_gpu = use_gpu
        self._engine: Any = None
        self._version = "unavailable"
        self._init_error: str | None = None

        if not self.is_available():
            self._init_error = self.availability_reason()
            return

        try:
            from paddleocr import PaddleOCR

            self._engine = PaddleOCR(use_angle_cls=True, lang=self.lang, use_gpu=self.use_gpu, show_log=False)
            try:
                self._version = version("paddleocr")
            except PackageNotFoundError:
                self._version = "unknown"
        except Exception as exc:
            self._init_error = f"Failed to initialize PaddleOCR: {exc}"

    @classmethod
    def is_available(cls) -> bool:
        try:
            import paddleocr  # noqa: F401
            return True
        except ImportError:
            return False

    @classmethod
    def availability_reason(cls) -> str | None:
        try:
            import paddleocr  # noqa: F401
            return None
        except ImportError:
            return "paddleocr package is not installed."

    @property
    def model_name(self) -> str:
        return "paddleocr"

    @property
    def model_version(self) -> str:
        return self._version

    def get_config(self) -> dict[str, Any]:
        return {"lang": self.lang, "use_gpu": self.use_gpu}

    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        if self._engine is None:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                success=False,
                error=self._init_error or "PaddleOCR is not available.",
            )
        if image_bgr is None or image_bgr.size == 0:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                success=False,
                error="Empty image array.",
            )

        start = time.perf_counter()
        try:
            raw_result = self._engine.ocr(image_bgr, cls=True)
            latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

            blocks: list[OCRBlock] = []
            texts: list[str] = []
            confidences: list[float] = []
            lines = raw_result[0] if raw_result and isinstance(raw_result[0], list) else []
            for item in lines:
                bbox, (txt, conf) = item[0], item[1]
                txt_str = str(txt).strip()
                conf_val = round(float(conf), 4)
                if txt_str:
                    blocks.append(OCRBlock(text=txt_str, confidence=conf_val, bbox=bbox))
                    texts.append(txt_str)
                    confidences.append(conf_val)

            full_text = "\n".join(texts).strip()
            mean_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
            extracted_fields = extract_all_fields(full_text)
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text=full_text,
                blocks=blocks,
                mean_confidence=mean_conf,
                latency_ms=latency_ms,
                success=True,
                extracted_fields=extracted_fields,
            )
        except Exception as exc:
            latency_ms = round((time.perf_counter() - start) * 1000.0, 3)
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                latency_ms=latency_ms,
                success=False,
                error=f"PaddleOCR inference failed: {exc}",
            )
