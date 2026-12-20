"""KYC Image Quality Engine.

Framework-independent computer-vision heuristics for evaluating image quality
(resolution, blur, brightness, contrast, and overall usability).

Limitations:
These metrics are image-quality heuristics, NOT biometric identity verification
or liveness detection. Thresholds are configurable and not universally valid
across all KYC document types, cameras, or lighting environments.
"""

from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

import cv2
import numpy as np


class QualityCategory(str, Enum):
    GOOD = "GOOD"
    ACCEPTABLE = "ACCEPTABLE"
    POOR = "POOR"


class ResolutionCategory(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


@dataclass(frozen=True)
class QualityThresholds:
    """Configurable thresholds for image quality heuristics."""

    blur_poor_threshold: float = 50.0
    blur_good_threshold: float = 150.0
    brightness_low_threshold: float = 55.0
    brightness_high_threshold: float = 205.0
    clipping_ratio_warning: float = 0.10
    contrast_low_threshold: float = 30.0
    min_recommended_width: int = 480
    min_recommended_height: int = 480
    high_res_min_pixels: int = 1_000_000


def _classify_resolution(width: int, height: int, thresholds: QualityThresholds) -> ResolutionCategory:
    pixels = width * height
    if width < thresholds.min_recommended_width or height < thresholds.min_recommended_height:
        return ResolutionCategory.LOW
    if pixels >= thresholds.high_res_min_pixels:
        return ResolutionCategory.HIGH
    return ResolutionCategory.MEDIUM


def _compute_blur_score(laplacian_var: float, thresholds: QualityThresholds) -> float:
    """Map Laplacian variance to a bounded 0-100 blur quality score (higher = sharper)."""
    if laplacian_var <= 0.0:
        return 0.0
    if laplacian_var >= thresholds.blur_good_threshold * 2.0:
        return 100.0
    if laplacian_var < thresholds.blur_poor_threshold:
        return round((laplacian_var / thresholds.blur_poor_threshold) * 40.0, 2)
    if laplacian_var < thresholds.blur_good_threshold:
        span = thresholds.blur_good_threshold - thresholds.blur_poor_threshold
        ratio = (laplacian_var - thresholds.blur_poor_threshold) / max(span, 1e-6)
        return round(40.0 + ratio * 35.0, 2)
    span = thresholds.blur_good_threshold
    ratio = (laplacian_var - thresholds.blur_good_threshold) / max(span, 1e-6)
    return round(min(100.0, 75.0 + ratio * 25.0), 2)


def analyze_image_quality(
    image_bgr: np.ndarray,
    *,
    colour_mode: str = "RGB",
    file_format: str = "UNKNOWN",
    file_size_bytes: int = 0,
    thresholds: QualityThresholds | None = None,
) -> dict[str, Any]:
    """Analyze image quality using configurable CV heuristics.

    Args:
        image_bgr: Decoded OpenCV image array (H, W, C) or (H, W).
        colour_mode: Original image colour mode (e.g. RGB, RGBA, L).
        file_format: Image file format (e.g. PNG, JPEG).
        file_size_bytes: Raw encoded file size in bytes.
        thresholds: Optional QualityThresholds override.

    Returns:
        Structured dictionary with properties, blur, brightness, contrast,
        usability assessment, thresholds used, and explanation.
    """
    if image_bgr is None or image_bgr.size == 0:
        raise ValueError("Input image array is empty.")

    cfg = thresholds or QualityThresholds()
    height, width = image_bgr.shape[:2]
    aspect_ratio = round(width / max(height, 1), 4)
    res_category = _classify_resolution(width, height, cfg)

    if len(image_bgr.shape) == 2:
        gray = image_bgr
    elif image_bgr.shape[2] == 4:
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGRA2GRAY)
    else:
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)

    # Blur assessment
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    blur_score = _compute_blur_score(laplacian_var, cfg)
    blur_warning = laplacian_var < cfg.blur_poor_threshold

    # Brightness & clipping assessment
    mean_brightness = float(np.mean(gray))
    brightness_std = float(np.std(gray))
    total_pixels = float(gray.size)
    dark_pixel_ratio = float(np.sum(gray <= 15) / total_pixels)
    bright_pixel_ratio = float(np.sum(gray >= 240) / total_pixels)
    underexposed = mean_brightness < cfg.brightness_low_threshold
    overexposed = mean_brightness > cfg.brightness_high_threshold
    brightness_warning = (
        underexposed
        or overexposed
        or dark_pixel_ratio > cfg.clipping_ratio_warning
        or bright_pixel_ratio > cfg.clipping_ratio_warning
    )

    # Contrast assessment
    p5, p50, p95 = [float(v) for v in np.percentile(gray, [5, 50, 95])]
    dynamic_range = p95 - p5
    grayscale_contrast = brightness_std
    low_contrast = grayscale_contrast < cfg.contrast_low_threshold
    contrast_warning = low_contrast

    # Usability & overall score
    resolution_suitable = res_category != ResolutionCategory.LOW

    # Weighted sub-scores (0-100)
    res_subscore = 100.0 if res_category == ResolutionCategory.HIGH else (80.0 if resolution_suitable else 35.0)
    brightness_distance = 0.0
    if underexposed:
        brightness_distance = cfg.brightness_low_threshold - mean_brightness
    elif overexposed:
        brightness_distance = mean_brightness - cfg.brightness_high_threshold
    brightness_subscore = max(0.0, 100.0 - brightness_distance * 1.5 - (dark_pixel_ratio + bright_pixel_ratio) * 50.0)
    contrast_subscore = min(100.0, (grayscale_contrast / max(cfg.contrast_low_threshold * 1.8, 1.0)) * 100.0)

    overall_score = round(
        0.35 * blur_score + 0.25 * brightness_subscore + 0.25 * contrast_subscore + 0.15 * res_subscore,
        2,
    )

    warnings: list[str] = []
    if not resolution_suitable:
        warnings.append(
            f"Low resolution ({width}x{height}); recommended minimum is "
            f"{cfg.min_recommended_width}x{cfg.min_recommended_height}."
        )
    if blur_warning:
        warnings.append(
            f"Image appears blurry (Laplacian variance {laplacian_var:.2f} < {cfg.blur_poor_threshold:.2f})."
        )
    if underexposed:
        warnings.append(
            f"Image appears underexposed (mean brightness {mean_brightness:.2f} < {cfg.brightness_low_threshold:.2f})."
        )
    if overexposed:
        warnings.append(
            f"Image appears overexposed (mean brightness {mean_brightness:.2f} > {cfg.brightness_high_threshold:.2f})."
        )
    if dark_pixel_ratio > cfg.clipping_ratio_warning:
        warnings.append(f"Significant dark-pixel clipping ({dark_pixel_ratio:.1%}).")
    if bright_pixel_ratio > cfg.clipping_ratio_warning:
        warnings.append(f"Significant bright-pixel clipping ({bright_pixel_ratio:.1%}).")
    if contrast_warning:
        warnings.append(
            f"Low grayscale contrast (std {grayscale_contrast:.2f} < {cfg.contrast_low_threshold:.2f})."
        )

    if overall_score >= 75.0 and not blur_warning and resolution_suitable and not contrast_warning:
        category = QualityCategory.GOOD
    elif overall_score >= 45.0:
        category = QualityCategory.ACCEPTABLE
    else:
        category = QualityCategory.POOR

    explanation = (
        "Image meets configured quality heuristics."
        if not warnings
        else "Quality issues detected: " + " ".join(warnings)
    )

    return {
        "properties": {
            "width": width,
            "height": height,
            "aspect_ratio": aspect_ratio,
            "colour_mode": colour_mode,
            "file_format": file_format,
            "file_size_bytes": file_size_bytes,
            "resolution_category": res_category.value,
        },
        "blur": {
            "laplacian_variance": round(laplacian_var, 4),
            "blur_score": blur_score,
            "is_blurry": blur_warning,
        },
        "brightness": {
            "mean_brightness": round(mean_brightness, 4),
            "brightness_std": round(brightness_std, 4),
            "underexposed": underexposed,
            "overexposed": overexposed,
            "dark_pixel_ratio": round(dark_pixel_ratio, 4),
            "bright_pixel_ratio": round(bright_pixel_ratio, 4),
        },
        "contrast": {
            "grayscale_contrast": round(grayscale_contrast, 4),
            "dynamic_range": round(dynamic_range, 4),
            "intensity_percentiles": {
                "p5": round(p5, 2),
                "p50": round(p50, 2),
                "p95": round(p95, 2),
            },
            "low_contrast": low_contrast,
        },
        "usability": {
            "resolution_suitable": resolution_suitable,
            "blur_warning": blur_warning,
            "brightness_warning": brightness_warning,
            "contrast_warning": contrast_warning,
            "warnings": warnings,
            "overall_score": overall_score,
            "quality_category": category.value,
            "explanation": explanation,
        },
        "thresholds_used": asdict(cfg),
        "limitations": (
            "These are image-quality heuristics only, not biometric identity verification or "
            "liveness detection. Thresholds are configurable and not universally valid for all KYC workflows."
        ),
    }
