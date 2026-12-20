"""Controlled Scenario Generation Engine.

Reproducible, benign capture-condition transformations for evaluating
KYC image-quality and downstream model robustness.

Does NOT generate synthetic biometric identities or deepfake media.
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable
import uuid

import cv2
import numpy as np


class ScenarioType(str, Enum):
    BRIGHTNESS = "brightness"
    CONTRAST = "contrast"
    GAUSSIAN_BLUR = "gaussian_blur"
    RESOLUTION_REDUCTION = "resolution_reduction"
    JPEG_COMPRESSION = "jpeg_compression"
    COMBINED_DEGRADATION = "combined_degradation"


@dataclass(frozen=True)
class ScenarioResult:
    """Output of a controlled scenario transformation."""

    scenario_id: str
    input_id: str
    scenario_type: str
    seed: int
    params: dict[str, Any]
    image_bgr: np.ndarray
    encoded_bytes: bytes
    output_format: str


def _apply_brightness(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    delta = float(params.get("delta", 0.0))
    if not -150.0 <= delta <= 150.0:
        raise ValueError("brightness delta must be between -150 and 150.")
    adjusted = image.astype(np.float32) + delta
    return np.clip(adjusted, 0, 255).astype(np.uint8)


def _apply_contrast(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    alpha = float(params.get("alpha", 1.0))
    if not 0.2 <= alpha <= 3.0:
        raise ValueError("contrast alpha must be between 0.2 and 3.0.")
    mean = np.mean(image, axis=(0, 1), keepdims=True)
    adjusted = (image.astype(np.float32) - mean) * alpha + mean
    return np.clip(adjusted, 0, 255).astype(np.uint8)


def _apply_gaussian_blur(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    kernel_size = int(params.get("kernel_size", 5))
    sigma = float(params.get("sigma", 1.5))
    if kernel_size < 3 or kernel_size > 31 or kernel_size % 2 == 0:
        raise ValueError("gaussian_blur kernel_size must be an odd integer between 3 and 31.")
    if sigma < 0.0 or sigma > 20.0:
        raise ValueError("gaussian_blur sigma must be between 0.0 and 20.0.")
    return cv2.GaussianBlur(image, (kernel_size, kernel_size), sigmaX=sigma)


def _apply_resolution_reduction(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    scale_factor = float(params.get("scale_factor", 0.5))
    if not 0.1 <= scale_factor <= 1.0:
        raise ValueError("resolution_reduction scale_factor must be between 0.1 and 1.0.")
    h, w = image.shape[:2]
    new_w = max(1, int(round(w * scale_factor)))
    new_h = max(1, int(round(h * scale_factor)))
    downsampled = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
    return cv2.resize(downsampled, (w, h), interpolation=cv2.INTER_LINEAR)


def _encode_jpeg(image: np.ndarray, quality: int) -> bytes:
    if not 5 <= quality <= 95:
        raise ValueError("jpeg_compression quality must be between 5 and 95.")
    ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise RuntimeError("Failed to encode image as JPEG.")
    return buf.tobytes()


def _apply_jpeg_compression(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    quality = int(params.get("quality", 40))
    encoded = _encode_jpeg(image, quality)
    decoded = cv2.imdecode(np.frombuffer(encoded, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if decoded is None:
        raise RuntimeError("Failed to decode JPEG-compressed image.")
    return decoded


def _apply_combined_degradation(image: np.ndarray, params: dict[str, Any], rng: np.random.Generator) -> np.ndarray:
    """Apply a deterministic sequence of capture-quality degradations."""
    out = image.copy()
    if "delta" in params:
        out = _apply_brightness(out, {"delta": params["delta"]}, rng)
    if "alpha" in params:
        out = _apply_contrast(out, {"alpha": params["alpha"]}, rng)
    if "kernel_size" in params or "sigma" in params:
        out = _apply_gaussian_blur(
            out,
            {"kernel_size": params.get("kernel_size", 5), "sigma": params.get("sigma", 1.2)},
            rng,
        )
    if "scale_factor" in params:
        out = _apply_resolution_reduction(out, {"scale_factor": params["scale_factor"]}, rng)
    if "quality" in params:
        out = _apply_jpeg_compression(out, {"quality": params["quality"]}, rng)
    return out


_SCENARIO_HANDLERS: dict[ScenarioType, Callable[[np.ndarray, dict[str, Any], np.random.Generator], np.ndarray]] = {
    ScenarioType.BRIGHTNESS: _apply_brightness,
    ScenarioType.CONTRAST: _apply_contrast,
    ScenarioType.GAUSSIAN_BLUR: _apply_gaussian_blur,
    ScenarioType.RESOLUTION_REDUCTION: _apply_resolution_reduction,
    ScenarioType.JPEG_COMPRESSION: _apply_jpeg_compression,
    ScenarioType.COMBINED_DEGRADATION: _apply_combined_degradation,
}


def generate_scenario(
    image_bgr: np.ndarray,
    *,
    scenario_type: ScenarioType | str,
    params: dict[str, Any] | None = None,
    input_id: str = "unknown",
    seed: int = 42,
    scenario_id: str | None = None,
) -> ScenarioResult:
    """Apply a validated, reproducible capture-condition transformation.

    Preserves the original input array and returns a new transformed image.
    """
    if image_bgr is None or image_bgr.size == 0:
        raise ValueError("Input image array is empty.")

    try:
        stype = ScenarioType(scenario_type)
    except ValueError as exc:
        raise ValueError(f"Unsupported scenario_type: {scenario_type}") from exc

    handler = _SCENARIO_HANDLERS[stype]
    safe_params = dict(params or {})
    rng = np.random.default_rng(seed)

    transformed = handler(image_bgr.copy(), safe_params, rng)

    if stype == ScenarioType.JPEG_COMPRESSION or (
        stype == ScenarioType.COMBINED_DEGRADATION and "quality" in safe_params
    ):
        quality = int(safe_params.get("quality", 40))
        encoded_bytes = _encode_jpeg(transformed, quality)
        output_format = "JPEG"
    else:
        ok, buf = cv2.imencode(".png", transformed)
        if not ok:
            raise RuntimeError("Failed to encode transformed image as PNG.")
        encoded_bytes = buf.tobytes()
        output_format = "PNG"

    return ScenarioResult(
        scenario_id=scenario_id or str(uuid.uuid4()),
        input_id=input_id,
        scenario_type=stype.value,
        seed=seed,
        params=safe_params,
        image_bgr=transformed,
        encoded_bytes=encoded_bytes,
        output_format=output_format,
    )
