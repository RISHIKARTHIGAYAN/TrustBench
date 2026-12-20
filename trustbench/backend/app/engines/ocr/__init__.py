"""OCR engine registry and factory."""

from app.engines.ocr.base import OCRAdapter, OCRBlock, OCRResult
from app.engines.ocr.registry import OCREngineRegistry, get_ocr_registry

_ADAPTER_CACHE: dict[str, OCRAdapter] = {}


def get_ocr_adapter(model_name: str = "rapidocr") -> OCRAdapter:
    """Return a cached OCR adapter instance by name using explicit registry lookup."""
    key = model_name.strip().lower()
    if key in _ADAPTER_CACHE:
        return _ADAPTER_CACHE[key]

    adapter = get_ocr_registry().create_adapter(key)
    _ADAPTER_CACHE[key] = adapter
    return adapter


def list_ocr_adapters() -> list[str]:
    """Return registered OCR adapter IDs."""
    return [e["engine_id"] for e in get_ocr_registry().list_engines()]


__all__ = [
    "OCRAdapter",
    "OCRBlock",
    "OCRResult",
    "OCREngineRegistry",
    "get_ocr_adapter",
    "get_ocr_registry",
    "list_ocr_adapters",
]
