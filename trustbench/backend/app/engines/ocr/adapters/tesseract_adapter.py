"""Tesseract OCR adapter implementation."""

from importlib.metadata import PackageNotFoundError, version
import shutil
import time
from typing import Any

import cv2
import numpy as np

from app.engines.ocr.base import OCRAdapter, OCRBlock, OCRResult
from app.engines.ocr_extraction import extract_all_fields


def _reconstruct_lines_from_tesseract_data(
    data: dict[str, Any],
) -> tuple[list[OCRBlock], str, float | None]:
    """Reconstruct line-preserving text, OCRBlocks, and mean confidence from image_to_data."""
    blocks: list[OCRBlock] = []
    confidences: list[float] = []
    lines_map: dict[tuple[int, int, int], list[tuple[int, str]]] = {}

    texts = data.get("text", [])
    n_items = len(texts)
    for i in range(n_items):
        txt = str(texts[i]).strip()
        if not txt:
            continue

        conf_raw = float(data["conf"][i])
        conf = round(conf_raw / 100.0, 4) if conf_raw >= 0 else None
        x = float(data["left"][i])
        y = float(data["top"][i])
        w = float(data["width"][i])
        h = float(data["height"][i])
        bbox = [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]
        blocks.append(OCRBlock(text=txt, confidence=conf, bbox=bbox))
        if conf is not None:
            confidences.append(conf)

        key = (
            int(data.get("block_num", [0] * n_items)[i]),
            int(data.get("par_num", [0] * n_items)[i]),
            int(data.get("line_num", [0] * n_items)[i]),
        )
        word_num = int(data.get("word_num", [i] * n_items)[i])
        lines_map.setdefault(key, []).append((word_num, txt))

    reconstructed_lines = [
        " ".join(tok for _, tok in sorted(words, key=lambda item: item[0]))
        for _, words in sorted(lines_map.items(), key=lambda item: item[0])
    ]
    full_text = "\n".join(reconstructed_lines).strip()
    mean_conf = round(sum(confidences) / len(confidences), 4) if confidences else None
    return blocks, full_text, mean_conf


class TesseractOCRAdapter(OCRAdapter):
    """OCR adapter backed by pytesseract + Tesseract binary."""

    def __init__(self, *, lang: str = "eng", psm: int = 6) -> None:
        self.lang = lang
        self.psm = psm
        self._pytesseract: Any = None
        self._version = "unavailable"
        self._init_error: str | None = None

        if not self.is_available():
            self._init_error = self.availability_reason()
            return

        try:
            import pytesseract
            self._pytesseract = pytesseract
            try:
                self._version = str(pytesseract.get_tesseract_version())
            except Exception:
                try:
                    self._version = version("pytesseract")
                except PackageNotFoundError:
                    self._version = "unknown"
        except Exception as exc:
            self._init_error = f"Failed to initialize Tesseract: {exc}"

    @classmethod
    def is_available(cls) -> bool:
        try:
            import pytesseract  # noqa: F401
        except ImportError:
            return False
        return shutil.which("tesseract") is not None

    @classmethod
    def availability_reason(cls) -> str | None:
        try:
            import pytesseract  # noqa: F401
        except ImportError:
            return "pytesseract package is not installed."
        if shutil.which("tesseract") is None:
            return "tesseract binary not found on PATH."
        return None

    @property
    def model_name(self) -> str:
        return "tesseract"

    @property
    def model_version(self) -> str:
        return self._version

    def get_config(self) -> dict[str, Any]:
        return {"lang": self.lang, "psm": self.psm}

    def extract_text(self, image_bgr: np.ndarray) -> OCRResult:
        if self._pytesseract is None:
            return OCRResult(
                model_name=self.model_name,
                model_version=self.model_version,
                full_text="",
                success=False,
                error=self._init_error or "Tesseract OCR is not available.",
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
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            config = f"--psm {self.psm}"
            data = self._pytesseract.image_to_data(
                rgb, lang=self.lang, config=config, output_type=self._pytesseract.Output.DICT
            )
            latency_ms = round((time.perf_counter() - start) * 1000.0, 3)

            blocks, full_text, mean_conf = _reconstruct_lines_from_tesseract_data(data)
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
                error=f"Tesseract inference failed: {exc}",
            )
