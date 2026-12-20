"""OCR engine registry for explicit selection and availability reporting."""

from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Callable

from app.engines.ocr.adapters.paddleocr_adapter import PaddleOCRAdapter
from app.engines.ocr.adapters.rapidocr_adapter import RapidOCRAdapter
from app.engines.ocr.adapters.tesseract_adapter import TesseractOCRAdapter
from app.engines.ocr.base import OCRAdapter


@dataclass(frozen=True)
class OCREngineSpec:
    """Metadata and factory for a registered OCR engine."""

    engine_id: str
    display_name: str
    factory: Callable[..., OCRAdapter]
    availability_fn: Callable[[], bool]
    reason_fn: Callable[[], str | None]
    package_name: str
    default_config: dict[str, Any]


def _safe_pkg_version(pkg: str) -> str | None:
    try:
        return version(pkg)
    except PackageNotFoundError:
        return None


class OCREngineRegistry:
    """Registry of supported OCR engines with explicit selection and no silent fallback."""

    def __init__(self) -> None:
        self._specs: dict[str, OCREngineSpec] = {}

    def register(self, spec: OCREngineSpec) -> None:
        self._specs[spec.engine_id] = spec

    def list_engines(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for spec in self._specs.values():
            available = spec.availability_fn()
            items.append(
                {
                    "engine_id": spec.engine_id,
                    "display_name": spec.display_name,
                    "available": available,
                    "version": _safe_pkg_version(spec.package_name) if available else None,
                    "unavailable_reason": None if available else spec.reason_fn(),
                    "default_config": spec.default_config,
                }
            )
        return items

    def get_engine_info(self, engine_id: str) -> dict[str, Any] | None:
        for item in self.list_engines():
            if item["engine_id"] == engine_id:
                return item
        return None

    def create_adapter(self, engine_id: str, **kwargs: Any) -> OCRAdapter:
        spec = self._specs.get(engine_id)
        if spec is None:
            supported = ", ".join(sorted(self._specs.keys()))
            raise ValueError(f"Unsupported OCR engine '{engine_id}'. Supported: {supported}.")
        if not spec.availability_fn():
            reason = spec.reason_fn() or "Dependencies not installed."
            raise ValueError(f"OCR engine '{engine_id}' is unavailable: {reason}")
        return spec.factory(**kwargs)


def _rapidocr_available() -> bool:
    try:
        import rapidocr_onnxruntime  # noqa: F401
        return True
    except ImportError:
        return False


def get_ocr_registry() -> OCREngineRegistry:
    """Return the default OCR engine registry."""
    registry = OCREngineRegistry()
    registry.register(
        OCREngineSpec(
            engine_id="rapidocr",
            display_name="RapidOCR (ONNX Runtime)",
            factory=RapidOCRAdapter,
            availability_fn=_rapidocr_available,
            reason_fn=lambda: None if _rapidocr_available() else "rapidocr-onnxruntime is not installed.",
            package_name="rapidocr-onnxruntime",
            default_config={},
        )
    )
    registry.register(
        OCREngineSpec(
            engine_id="tesseract",
            display_name="Tesseract OCR",
            factory=TesseractOCRAdapter,
            availability_fn=TesseractOCRAdapter.is_available,
            reason_fn=TesseractOCRAdapter.availability_reason,
            package_name="pytesseract",
            default_config={"lang": "eng", "psm": 6},
        )
    )
    registry.register(
        OCREngineSpec(
            engine_id="paddleocr",
            display_name="PaddleOCR (CPU)",
            factory=PaddleOCRAdapter,
            availability_fn=PaddleOCRAdapter.is_available,
            reason_fn=PaddleOCRAdapter.availability_reason,
            package_name="paddleocr",
            default_config={"lang": "en", "use_gpu": False},
        )
    )
    return registry
