"""Unit tests for the KYC Image Quality Engine."""

import cv2
import numpy as np

from app.engines.quality_engine import QualityCategory, QualityThresholds, analyze_image_quality


def test_sharp_high_contrast_image_is_good(sharp_image_bgr: np.ndarray) -> None:
    result = analyze_image_quality(sharp_image_bgr, colour_mode="RGB", file_format="PNG", file_size_bytes=12345)
    assert result["properties"]["width"] == 640
    assert result["properties"]["height"] == 480
    assert result["blur"]["is_blurry"] is False
    assert result["brightness"]["underexposed"] is False
    assert result["brightness"]["overexposed"] is False
    assert result["contrast"]["low_contrast"] is False
    assert result["usability"]["quality_category"] == QualityCategory.GOOD.value
    assert result["usability"]["overall_score"] >= 75.0


def test_blurry_image_triggers_blur_warning(sharp_image_bgr: np.ndarray) -> None:
    blurred = cv2.GaussianBlur(sharp_image_bgr, (25, 25), sigmaX=8.0)
    result = analyze_image_quality(blurred)
    assert result["blur"]["is_blurry"] is True
    assert result["usability"]["blur_warning"] is True
    assert result["blur"]["laplacian_variance"] < 50.0


def test_underexposed_and_overexposed_detection() -> None:
    dark = np.full((500, 500, 3), 10, dtype=np.uint8)
    dark_res = analyze_image_quality(dark)
    assert dark_res["brightness"]["underexposed"] is True
    assert dark_res["brightness"]["dark_pixel_ratio"] > 0.9
    assert dark_res["usability"]["brightness_warning"] is True

    bright = np.full((500, 500, 3), 245, dtype=np.uint8)
    bright_res = analyze_image_quality(bright)
    assert bright_res["brightness"]["overexposed"] is True
    assert bright_res["brightness"]["bright_pixel_ratio"] > 0.9
    assert bright_res["usability"]["brightness_warning"] is True


def test_low_contrast_detection() -> None:
    flat = np.full((500, 500, 3), 128, dtype=np.uint8)
    flat[0:250, :] = 132
    result = analyze_image_quality(flat)
    assert result["contrast"]["low_contrast"] is True
    assert result["usability"]["contrast_warning"] is True


def test_configurable_thresholds_change_classification(sharp_image_bgr: np.ndarray) -> None:
    strict = QualityThresholds(min_recommended_width=1000, min_recommended_height=1000)
    result = analyze_image_quality(sharp_image_bgr, thresholds=strict)
    assert result["usability"]["resolution_suitable"] is False
    assert result["properties"]["resolution_category"] == "LOW"
