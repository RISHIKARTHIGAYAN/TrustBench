"""Service layer orchestrating image validation, quality analysis, and scenario preview."""

import base64
import hashlib
import json
from typing import Any

from app.core.config import Settings
from app.core.logging import get_logger
from app.engines.quality_engine import QualityThresholds, analyze_image_quality
from app.engines.scenario_engine import generate_scenario
from app.utils.image_io import decode_and_validate_image

logger = get_logger(__name__)


def _build_thresholds(settings: Settings) -> QualityThresholds:
    return QualityThresholds(
        blur_poor_threshold=settings.blur_poor_threshold,
        blur_good_threshold=settings.blur_good_threshold,
        brightness_low_threshold=settings.brightness_low_threshold,
        brightness_high_threshold=settings.brightness_high_threshold,
        contrast_low_threshold=settings.contrast_low_threshold,
        min_recommended_width=settings.min_recommended_width,
        min_recommended_height=settings.min_recommended_height,
    )


def analyze_uploaded_image(raw_bytes: bytes, settings: Settings) -> dict[str, Any]:
    """Validate an uploaded image and run the KYC Image Quality Engine."""
    decoded = decode_and_validate_image(
        raw_bytes,
        max_upload_bytes=settings.max_upload_bytes,
        max_width=settings.max_image_width,
        max_height=settings.max_image_height,
        max_pixels=settings.max_image_pixels,
    )
    thresholds = _build_thresholds(settings)
    result = analyze_image_quality(
        decoded.image_bgr,
        colour_mode=decoded.colour_mode,
        file_format=decoded.file_format,
        file_size_bytes=decoded.file_size_bytes,
        thresholds=thresholds,
    )
    logger.info(
        "Quality analysis completed | format=%s | size=%d | category=%s",
        decoded.file_format,
        decoded.file_size_bytes,
        result["usability"]["quality_category"],
    )
    return result


def preview_scenario(
    raw_bytes: bytes,
    *,
    scenario_type: str,
    params_json: str,
    seed: int,
    input_id: str | None,
    settings: Settings,
) -> dict[str, Any]:
    """Validate an uploaded image, apply a controlled scenario, and return metadata + base64 image."""
    decoded = decode_and_validate_image(
        raw_bytes,
        max_upload_bytes=settings.max_upload_bytes,
        max_width=settings.max_image_width,
        max_height=settings.max_image_height,
        max_pixels=settings.max_image_pixels,
    )

    try:
        parsed_params = json.loads(params_json) if params_json.strip() else {}
    except json.JSONDecodeError as exc:
        raise ValueError("params must be valid JSON.") from exc

    if not isinstance(parsed_params, dict):
        raise ValueError("params must be a JSON object.")

    resolved_input_id = input_id or hashlib.sha256(raw_bytes).hexdigest()[:16]
    scenario_result = generate_scenario(
        decoded.image_bgr,
        scenario_type=scenario_type,
        params=parsed_params,
        input_id=resolved_input_id,
        seed=seed,
    )

    logger.info(
        "Scenario preview generated | scenario_id=%s | type=%s | seed=%d",
        scenario_result.scenario_id,
        scenario_result.scenario_type,
        scenario_result.seed,
    )

    return {
        "scenario_id": scenario_result.scenario_id,
        "input_id": scenario_result.input_id,
        "scenario_type": scenario_result.scenario_type,
        "seed": scenario_result.seed,
        "params": scenario_result.params,
        "output_format": scenario_result.output_format,
        "image_base64": base64.b64encode(scenario_result.encoded_bytes).decode("ascii"),
    }
