"""RapidOCR (ONNXRuntime) adapter implementation.

Modified for template-aware structured OCR field extraction (Priority 2).
Preserves raw OCR output never uses ground truth to generate predictions.
"""
from importlib.metadata import PackageNotFoundError, version
import time

from app.engines.ocr_extraction import extract_all_fields
import numpy as np

from app.engines.ocr.base import OCRAdapter, OCRBlock, OCRResult


class RapidOCRAdapter(OCRAdapter):
    """Genuine OCR adapter backed by rapidocr-onnxruntime."""

    def __init__(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR
        except ImportError as exc:
            raise RuntimeError(
                "rapidocr-onnxruntime is not installed. Install it to use RapidOCRAdapter."
            ) from exc

        self._engine = RapidOCR()
        try:
            self._version = version("rapidocr-onnxruntime")
        except PackageNotFoundError:
            self._version = "unknown"

    @property
    def model_name(self) -> str:
        return "rapidocr"

    @property
    def model_version(self) -> str:
        return self._version

    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        if image_bgr is None or image_bgr.size == 0:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                success=False,
                error="Empty image array.",
            )

        start = time.perf_counter()
        raw_result, _ = self._engine(image_bgr)
        latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

        blocks: list[OCRBlock] = []
        texts: list[str] = []
        confidences: list[float] = []

        if raw_result:
            for item in raw_result:
                # RapidOCR returns [bbox, text, confidence]
                bbox_raw, text, conf = item[0], str(item[1]), float(item[2])
                bbox = [[float(pt[0]), float(pt[1])] for pt in bbox_raw]
                blocks.append(OCRBlock(text=text, confidence=round(conf, 4), bbox=bbox))
                texts.append(text)
                confidences.append(conf)

        mean_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
        full_text = "\n".join(texts)

        # Structured field extraction (Priority 2) - using the shared extraction engine
        extracted_fields = extract_all_fields(full_text)

        return OCRResult(
            model_name=self.model_name,
            model_version=self.model_version,
            full_text=full_text,
            blocks=blocks,
            mean_confidence=mean_conf,
            latency_ms=latency_ms,
            success=True,
            extracted_fields=extracted_fields if extracted_fields else None,
            field_classifications=None,
        )
