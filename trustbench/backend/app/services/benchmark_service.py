"""Service layer for OCR analysis and benchmark experiments."""

from typing import Any

from app.core.config import Settings
from app.core.db import ExperimentStore
from app.core.logging import get_logger
from app.engines.benchmark_runner import compare_experiments, run_benchmark_experiment
from app.engines.ocr import get_ocr_adapter
from app.utils.image_io import decode_and_validate_image

logger = get_logger(__name__)


def get_experiment_store(settings: Settings) -> ExperimentStore:
    return ExperimentStore(settings.database_path)


def analyze_image_ocr(raw_bytes: bytes, model_name: str, settings: Settings) -> dict[str, Any]:
    """Validate uploaded image and run the requested OCR adapter."""
    decoded = decode_and_validate_image(
        raw_bytes,
        max_upload_bytes=settings.max_upload_bytes,
        max_width=settings.max_image_width,
        max_height=settings.max_image_height,
        max_pixels=settings.max_image_pixels,
    )
    adapter = get_ocr_adapter(model_name)
    ocr_res = adapter.extract_text(decoded.image_bgr)
    if not ocr_res.success:
        raise RuntimeError(ocr_res.error or "OCR extraction failed.")

    logger.info(
        "OCR analysis completed | model=%s | blocks=%d | latency_ms=%.2f",
        ocr_res.model_name,
        len(ocr_res.blocks),
        ocr_res.latency_ms,
    )
    return {
        "model_name": ocr_res.model_name,
        "model_version": ocr_res.model_version,
        "full_text": ocr_res.full_text,
        "blocks": [
            {"text": b.text, "confidence": b.confidence, "bbox": b.bbox}
            for b in ocr_res.blocks
        ],
        "mean_confidence": ocr_res.mean_confidence,
        "latency_ms": ocr_res.latency_ms,
        "limitations": (
            "OCR text extraction accuracy alone does not establish document authenticity "
            "or biometric identity verification."
        ),
    }


def run_and_persist_experiment(
    *,
    ocr_model: str,
    sample_count: int,
    seed: int,
    scenarios: list[dict[str, Any]] | None,
    settings: Settings,
) -> dict[str, Any]:
    """Run a synthetic KYC OCR robustness benchmark and persist to SQLite."""
    adapter = get_ocr_adapter(ocr_model)
    experiment, results = run_benchmark_experiment(
        adapter,
        sample_count=sample_count,
        seed=seed,
        scenarios=scenarios,
        software_version=settings.app_version,
    )
    store = get_experiment_store(settings)
    store.save_experiment(experiment, results)
    logger.info(
        "Experiment completed | id=%s | model=%s | samples=%d | failures=%d",
        experiment["experiment_id"],
        ocr_model,
        experiment["sample_count"],
        experiment["failure_count"],
    )
    return {**experiment, "results": results}


def run_benchmark_with_dataset(
    *,
    ocr_model: str,
    dataset_id: str,
    version: str,
    sample_count: int | None = None,
    seed: int = 42,
    scenarios: list[dict[str, Any]] | None = None,
    settings: Settings,
) -> dict[str, Any]:
    """Run a benchmark experiment using an existing dataset.

    Loads samples from the specified dataset version and runs the OCR
    benchmark evaluation, persisting results to the experiment store.

    Returns the experiment dict with results.
    """
    from app.core.db import ExperimentStore
    from app.engines.ocr import get_ocr_adapter
    from app.engines.benchmark_runner import run_benchmark_experiment

    store = ExperimentStore(settings.database_path)

    # Retrieve dataset version
    ds_version = store.get_dataset_version(dataset_id, version)
    if ds_version is None:
        raise ValueError(f"Dataset version {version} not found for dataset {dataset_id}")

    # Get samples for this version
    samples_list = store.list_dataset_samples(dataset_id, version)
    if not samples_list:
        raise ValueError(f"No samples found for dataset {dataset_id} version {version}")

    # Limit sample count if requested
    if sample_count is not None:
        samples_list = samples_list[:sample_count]
    if not samples_list:
        raise ValueError(f"Dataset {dataset_id} version {version} has no samples")

    import json
    import cv2
    from pathlib import Path
    from app.engines.synthetic_docs import SyntheticDocumentSample

    converted_samples: list[SyntheticDocumentSample] = []
    for s in samples_list:
        img_ref = s.get("image_reference") or ""
        img_path = Path(img_ref)
        if not img_ref or not img_path.is_file():
            raise ValueError(f"Sample {s.get('sample_id')} image file not found: {img_ref}")
        image_bgr = cv2.imread(str(img_path))
        if image_bgr is None:
            raise ValueError(f"Sample {s.get('sample_id')} image could not be decoded: {img_ref}")
        raw_fields = s.get("ground_truth_fields_json") or "{}"
        fields = json.loads(raw_fields) if isinstance(raw_fields, str) else raw_fields
        gt_text = "\n".join(str(v) for v in fields.values()) if fields else ""
        converted_samples.append(
            SyntheticDocumentSample(
                sample_id=s["sample_id"],
                image_bgr=image_bgr,
                ground_truth_text=gt_text,
                fields=fields,
            )
        )

    # Initialize OCR adapter
    adapter = get_ocr_adapter(ocr_model)

    # Run benchmark experiment using dataset samples
    experiment, results = run_benchmark_experiment(
        adapter,
        samples=converted_samples,
        seed=seed,
        scenarios=scenarios,
        software_version=settings.app_version,
        dataset_id=dataset_id,
        dataset_version=version,
    )

    # Persist experiment
    store.save_experiment(experiment, results)

    logger.info(
        "Dataset-backed experiment completed | id=%s | model=%s | dataset=%s/%s | samples=%d | failures=%d",
        experiment["experiment_id"],
        ocr_model,
        dataset_id,
        version,
        experiment["sample_count"],
        experiment["failure_count"],
    )

    return experiment
    return experiment


def compare_stored_experiments(
    baseline_id: str,
    candidate_id: str,
    settings: Settings,
) -> dict[str, Any]:
    """Load two persisted experiments and return their metric comparison."""
    store = get_experiment_store(settings)
    baseline = store.get_experiment(baseline_id)
    if baseline is None:
        raise KeyError(f"Baseline experiment '{baseline_id}' not found.")
    candidate = store.get_experiment(candidate_id)
    if candidate is None:
        raise KeyError(f"Candidate experiment '{candidate_id}' not found.")
    return compare_experiments(
        baseline,
        candidate,
        baseline_results=store.get_experiment_results(baseline_id),
        candidate_results=store.get_experiment_results(candidate_id),
    )
