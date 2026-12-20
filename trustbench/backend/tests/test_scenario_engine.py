"""Unit tests for the Controlled Scenario Generation Engine."""

import numpy as np
import pytest

from app.engines.scenario_engine import ScenarioType, generate_scenario


@pytest.mark.parametrize(
    "scenario_type,params",
    [
        (ScenarioType.BRIGHTNESS, {"delta": -40}),
        (ScenarioType.CONTRAST, {"alpha": 0.5}),
        (ScenarioType.GAUSSIAN_BLUR, {"kernel_size": 7, "sigma": 2.0}),
        (ScenarioType.RESOLUTION_REDUCTION, {"scale_factor": 0.5}),
        (ScenarioType.JPEG_COMPRESSION, {"quality": 20}),
        (
            ScenarioType.COMBINED_DEGRADATION,
            {"delta": -20, "alpha": 0.8, "kernel_size": 5, "scale_factor": 0.6, "quality": 30},
        ),
    ],
)
def test_all_scenarios_preserve_input_and_transform(
    sharp_image_bgr: np.ndarray,
    scenario_type: ScenarioType,
    params: dict,
) -> None:
    original_copy = sharp_image_bgr.copy()
    res = generate_scenario(
        sharp_image_bgr,
        scenario_type=scenario_type,
        params=params,
        input_id="test-input-1",
        seed=123,
    )
    assert np.array_equal(sharp_image_bgr, original_copy)
    assert res.input_id == "test-input-1"
    assert res.seed == 123
    assert res.image_bgr.shape == sharp_image_bgr.shape
    assert len(res.encoded_bytes) > 0


def test_deterministic_scenario_reproduction(sharp_image_bgr: np.ndarray) -> None:
    params = {"delta": -25, "alpha": 0.75, "kernel_size": 5, "quality": 35}
    res1 = generate_scenario(
        sharp_image_bgr,
        scenario_type=ScenarioType.COMBINED_DEGRADATION,
        params=params,
        seed=99,
    )
    res2 = generate_scenario(
        sharp_image_bgr,
        scenario_type=ScenarioType.COMBINED_DEGRADATION,
        params=params,
        seed=99,
    )
    assert np.array_equal(res1.image_bgr, res2.image_bgr)
    assert res1.encoded_bytes == res2.encoded_bytes
    assert res1.scenario_id != res2.scenario_id


def test_invalid_scenario_parameters_raise_value_error(sharp_image_bgr: np.ndarray) -> None:
    with pytest.raises(ValueError):
        generate_scenario(sharp_image_bgr, scenario_type="unknown_type")

    with pytest.raises(ValueError):
        generate_scenario(sharp_image_bgr, scenario_type=ScenarioType.GAUSSIAN_BLUR, params={"kernel_size": 4})

    with pytest.raises(ValueError):
        generate_scenario(sharp_image_bgr, scenario_type=ScenarioType.JPEG_COMPRESSION, params={"quality": 100})
