"""Batch scenario evaluation runner and experiment comparison engine."""

from datetime import datetime, timezone
from statistics import median
from typing import Any
import uuid

from app.engines.metrics import compute_cer, compute_exact_match, compute_wer
from app.engines.normalization import DEFAULT_POLICY
from app.engines.ocr.base import OCRAdapter
from app.engines.ocr.extractors.field_extractor import evaluate_field_extraction
from app.engines.ocr_extraction import extract_all_fields
from app.engines.quality_engine import analyze_image_quality
from app.engines.scenario_engine import generate_scenario
from app.engines.statistics import (
    bootstrap_ci,
    cluster_bootstrap_ci,
    paired_bootstrap_diff_ci,
    paired_cluster_bootstrap_diff_ci,
)
from app.engines.synthetic_docs import SyntheticDocumentSample, generate_synthetic_dataset

EVALUATION_VERSION = "1.2.0"

DEFAULT_BENCHMARK_SCENARIOS: list[dict[str, Any]] = [
    {"name": "original", "scenario_type": "original", "params": {}},
    {"name": "brightness_dark", "scenario_type": "brightness", "params": {"delta": -60}},
    {"name": "contrast_low", "scenario_type": "contrast", "params": {"alpha": 0.5}},
    {"name": "gaussian_blur", "scenario_type": "gaussian_blur", "params": {"kernel_size": 7, "sigma": 2.0}},
    {"name": "low_resolution", "scenario_type": "resolution_reduction", "params": {"scale_factor": 0.4}},
    {"name": "jpeg_compressed", "scenario_type": "jpeg_compression", "params": {"quality": 20}},
    {
        "name": "combined_degradation",
        "scenario_type": "combined_degradation",
        "params": {"delta": -40, "alpha": 0.7, "kernel_size": 5, "sigma": 1.5, "scale_factor": 0.6, "quality": 30},
    },
]


def _compute_cluster_cis(succeeded: list[dict[str, Any]], *, seed: int) -> dict[str, Any]:
    """Group succeeded rows by sample_id and compute document-level cluster bootstrap CIs."""
    by_doc: dict[str, list[dict[str, Any]]] = {}
    for r in succeeded:
        by_doc.setdefault(r["sample_id"], []).append(r)
    doc_ids = sorted(by_doc.keys())
    return {
        metric: cluster_bootstrap_ci(
            [[r[metric] for r in by_doc[doc_id]] for doc_id in doc_ids],
            seed=seed,
        )
        for metric in ("cer", "wer", "field_accuracy", "normalized_field_accuracy")
    }


def _aggregate_rows(rows: list[dict[str, Any]], *, seed: int = 42) -> dict[str, Any]:
    """Aggregate per-case benchmark rows.

    Denominators:
    - success_rate, failure_rate: divided by total attempted samples (sample_count).
    - mean_cer, mean_wer, exact_match_rate, mean_field_accuracy,
      mean_normalized_field_accuracy, mean_field_coverage,
      mean_latency_ms, median_latency_ms: divided by/computed over succeeded samples.
    """
    total = len(rows)
    succeeded = [r for r in rows if r["success"]]
    success_count = len(succeeded)
    failure_count = total - success_count
    if total == 0 or success_count == 0:
        return {
            "sample_count": total,
            "success_count": 0,
            "failure_count": failure_count,
            "success_rate": 0.0,
            "failure_rate": round(failure_count / total, 4) if total > 0 else 0.0,
            "mean_cer": None,
            "mean_wer": None,
            "exact_match_rate": 0.0,
            "mean_field_accuracy": None,
            "mean_normalized_field_accuracy": None,
            "mean_field_coverage": None,
            "mean_latency_ms": None,
            "median_latency_ms": None,
            "per_field_breakdown": {},
        }

    latencies = [r["latency_ms"] for r in succeeded if r.get("latency_ms") is not None]
    per_field_counts: dict[str, dict[str, int]] = {}
    for r in succeeded:
        for fname, fdetail in (r.get("field_details") or {}).items():
            counts = per_field_counts.setdefault(
                fname, {"exact": 0, "normalized": 0, "partial": 0, "missing": 0, "incorrect": 0}
            )
            cls = fdetail.get("classification", "incorrect")
            counts[cls] = counts.get(cls, 0) + 1

    per_field_breakdown: dict[str, dict[str, Any]] = {}
    for fname, counts in sorted(per_field_counts.items()):
        per_field_breakdown[fname] = {
            **counts,
            "exact_rate": round(counts["exact"] / success_count, 4),
            "normalized_rate": round((counts["exact"] + counts["normalized"]) / success_count, 4),
        }

    return {
        "sample_count": total,
        "success_count": success_count,
        "failure_count": failure_count,
        "success_rate": round(success_count / total, 4),
        "failure_rate": round(failure_count / total, 4),
        "mean_cer": round(sum(r["cer"] for r in succeeded) / success_count, 4),
        "mean_wer": round(sum(r["wer"] for r in succeeded) / success_count, 4),
        "exact_match_rate": round(sum(1 for r in succeeded if r["exact_match"]) / success_count, 4),
        "mean_field_accuracy": round(sum(r["field_accuracy"] for r in succeeded) / success_count, 4),
        "mean_normalized_field_accuracy": round(
            sum(r["normalized_field_accuracy"] for r in succeeded) / success_count, 4
        ),
        "mean_field_coverage": round(sum(r["field_coverage"] for r in succeeded) / success_count, 4),
        "mean_latency_ms": round(sum(latencies) / len(latencies), 3) if latencies else None,
        "median_latency_ms": round(float(median(latencies)), 3) if latencies else None,
        "first_inference_ms": round(latencies[0], 3) if latencies else None,
        "warm_mean_latency_ms": round(sum(latencies[1:]) / len(latencies[1:]), 3)
        if len(latencies) > 1
        else None,
        "per_field_breakdown": per_field_breakdown,
        "confidence_intervals": _compute_cluster_cis(succeeded, seed=seed),
    }


def _sample_to_dict(sample) -> dict:
    """Convert a SyntheticDocumentSample or dict to a standardized dict format."""
    if isinstance(sample, dict):
        return {
            "sample_id": sample.get("sample_id", ""),
            "image_bgr": sample.get("image_bgr"),
            "ground_truth_text": sample.get("ground_truth_text", ""),
            "fields": sample.get("fields", {}),
        }
    # SyntheticDocumentSample object
    return {
        "sample_id": sample.sample_id,
        "image_bgr": sample.image_bgr,
        "ground_truth_text": sample.ground_truth_text,
        "fields": sample.fields,
    }
def run_benchmark_experiment(
    ocr_adapter: OCRAdapter,
    *,
    samples: list[SyntheticDocumentSample] | list[dict] | None = None,
    sample_count: int = 3,
    seed: int = 42,
    scenarios: list[dict[str, Any]] | None = None,
    dataset_id: str = "synthetic_kyc_v1",
    dataset_version: str = "1.0.0",
    software_version: str = "0.1.0",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Run baseline and degraded-scenario OCR evaluation on a dataset."""
    dataset = samples if samples is not None else generate_synthetic_dataset(count=sample_count, seed=seed)
    scenario_list = scenarios if scenarios is not None else DEFAULT_BENCHMARK_SCENARIOS
    experiment_id = str(uuid.uuid4())
    results: list[dict[str, Any]] = []

    for sc in scenario_list:
        sc_name = sc.get("name") or sc["scenario_type"]
        sc_type = sc["scenario_type"]
        sc_params = sc.get("params", {})

        for sample in dataset:
            try:
                if sc_type == "original":
                    eval_img = sample.image_bgr
                else:
                    sc_res = generate_scenario(
                        sample.image_bgr,
                        scenario_type=sc_type,
                        params=sc_params,
                        input_id=sample.sample_id,
                        seed=seed,
                    )
                    eval_img = sc_res.image_bgr

                quality = analyze_image_quality(eval_img)
                ocr_res = ocr_adapter.extract_text(eval_img)
                if not ocr_res.success:
                    raise RuntimeError(ocr_res.error or "OCR extraction failed.")

                cer = compute_cer(sample.ground_truth_text, ocr_res.full_text)
                wer = compute_wer(sample.ground_truth_text, ocr_res.full_text)
                exact = compute_exact_match(sample.ground_truth_text, ocr_res.full_text)
                extracted_fields = (
                    ocr_res.extracted_fields
                    if ocr_res.extracted_fields is not None
                    else extract_all_fields(ocr_res.full_text)
                )
                field_eval = evaluate_field_extraction(extracted_fields, sample.fields)
                total_fields = field_eval["total_fields"]
                cls_counts = field_eval["classifications"]
                norm_field_acc = (
                    round((cls_counts["exact"] + cls_counts["normalized"]) / total_fields, 4)
                    if total_fields > 0
                    else 0.0
                )
                field_details = {
                    fname: {
                        "predicted": extracted_fields.get(fname, ""),
                        "ground_truth": sample.fields.get(fname, ""),
                        "classification": f_res["classification"],
                    }
                    for fname, f_res in field_eval["field_results"].items()
                }

                results.append(
                    {
                        "sample_id": sample.sample_id,
                        "scenario_name": sc_name,
                        "scenario_params": sc_params,
                        "success": True,
                        "error": None,
                        "cer": cer,
                        "wer": wer,
                        "exact_match": exact,
                        "field_accuracy": field_eval["exact_rate"],
                        "normalized_field_accuracy": norm_field_acc,
                        "field_coverage": field_eval["accuracy"],
                        "field_details": field_details,
                        "latency_ms": ocr_res.latency_ms,
                        "mean_confidence": ocr_res.mean_confidence,
                        "quality_score": quality["usability"]["overall_score"],
                        "quality_category": quality["usability"]["quality_category"],
                        "extracted_text": ocr_res.full_text,
                    }
                )
            except Exception as exc:
                results.append(
                    {
                        "sample_id": sample.sample_id,
                        "scenario_name": sc_name,
                        "scenario_params": sc_params,
                        "success": False,
                        "error": str(exc),
                        "cer": None,
                        "wer": None,
                        "exact_match": False,
                        "field_accuracy": None,
                        "normalized_field_accuracy": None,
                        "field_coverage": None,
                        "field_details": None,
                        "latency_ms": None,
                        "mean_confidence": None,
                        "quality_score": None,
                        "quality_category": None,
                        "extracted_text": None,
                    }
                )

    per_scenario: dict[str, dict[str, Any]] = {}
    for sc in scenario_list:
        sc_name = sc.get("name") or sc["scenario_type"]
        sc_rows = [r for r in results if r["scenario_name"] == sc_name]
        per_scenario[sc_name] = _aggregate_rows(sc_rows, seed=seed)

    # Compute degradation relative to 'original' baseline if present
    baseline_metrics = per_scenario.get("original")
    if baseline_metrics and baseline_metrics.get("mean_cer") is not None:
        for sc_name, metrics in per_scenario.items():
            if metrics.get("mean_cer") is not None:
                metrics["cer_degradation"] = round(metrics["mean_cer"] - baseline_metrics["mean_cer"], 4)
                metrics["wer_degradation"] = round(metrics["mean_wer"] - baseline_metrics["mean_wer"], 4)
                metrics["field_accuracy_delta"] = round(
                    metrics["mean_field_accuracy"] - baseline_metrics["mean_field_accuracy"], 4
                )

    aggregate = _aggregate_rows(results, seed=seed)
    experiment = {
        "experiment_id": experiment_id,
        "dataset_id": dataset_id,
        "dataset_version": dataset_version,
        "ocr_model": ocr_adapter.model_name,
        "ocr_version": ocr_adapter.model_version,
        "software_version": software_version,
        "evaluation_version": EVALUATION_VERSION,
        "normalization_config": DEFAULT_POLICY.to_dict(),
        "execution_config": {
            "sample_count": len(dataset),
            "scenario_count": len(scenario_list),
            "seed": seed,
        },
        "seed": seed,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "sample_count": aggregate["sample_count"],
        "success_count": aggregate["success_count"],
        "failure_count": aggregate["failure_count"],
        "scenarios": scenario_list,
        "aggregate_metrics": aggregate,
        "per_scenario_metrics": per_scenario,
    }
    return experiment, results


def compare_experiments(
    baseline: dict[str, Any],
    candidate: dict[str, Any],
    *,
    baseline_results: list[dict[str, Any]] | None = None,
    candidate_results: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare two persisted experiments and return aggregate, field, and scenario-level deltas."""
    b_agg = baseline["aggregate_metrics"]
    c_agg = candidate["aggregate_metrics"]

    def _delta(b_dict: dict[str, Any], c_dict: dict[str, Any], key: str) -> float | None:
        if b_dict.get(key) is None or c_dict.get(key) is None:
            return None
        return round(c_dict[key] - b_dict[key], 4)

    b_scenarios = baseline.get("per_scenario_metrics") or {}
    c_scenarios = candidate.get("per_scenario_metrics") or {}
    all_scenarios = sorted(set(b_scenarios.keys()) | set(c_scenarios.keys()))
    per_scenario_deltas: dict[str, dict[str, float | None]] = {}
    for sc_name in all_scenarios:
        b_sc = b_scenarios.get(sc_name, {})
        c_sc = c_scenarios.get(sc_name, {})
        per_scenario_deltas[sc_name] = {
            "mean_cer_delta": _delta(b_sc, c_sc, "mean_cer"),
            "mean_wer_delta": _delta(b_sc, c_sc, "mean_wer"),
            "mean_field_accuracy_delta": _delta(b_sc, c_sc, "mean_field_accuracy"),
            "mean_normalized_field_accuracy_delta": _delta(b_sc, c_sc, "mean_normalized_field_accuracy"),
            "mean_latency_ms_delta": _delta(b_sc, c_sc, "mean_latency_ms"),
            "failure_rate_delta": _delta(b_sc, c_sc, "failure_rate"),
        }

    # Per-field deltas
    b_fields = b_agg.get("per_field_breakdown") or {}
    c_fields = c_agg.get("per_field_breakdown") or {}
    all_fields = sorted(set(b_fields.keys()) | set(c_fields.keys()))
    per_field_deltas: dict[str, dict[str, float | None]] = {}
    for fname in all_fields:
        bf = b_fields.get(fname, {})
        cf = c_fields.get(fname, {})
        per_field_deltas[fname] = {
            "exact_rate_delta": _delta(bf, cf, "exact_rate"),
            "normalized_rate_delta": _delta(bf, cf, "normalized_rate"),
        }

    # Paired comparison detection: require matching dataset_id, dataset_version, seed, and normalization_config
    same_context = (
        baseline.get("dataset_id") == candidate.get("dataset_id")
        and baseline.get("dataset_version") == candidate.get("dataset_version")
        and baseline.get("seed") == candidate.get("seed")
        and baseline.get("normalization_config") == candidate.get("normalization_config")
    )
    paired_cis: dict[str, Any] = {}
    paired_count = 0
    is_paired = False
    if same_context and baseline_results and candidate_results:
        b_map = {
            (r["sample_id"], r["scenario_name"]): r
            for r in baseline_results
            if r.get("success")
        }
        c_map = {
            (r["sample_id"], r["scenario_name"]): r
            for r in candidate_results
            if r.get("success")
        }
        common_keys = sorted(set(b_map.keys()) & set(c_map.keys()))
        paired_count = len(common_keys)
        if paired_count > 0:
            is_paired = True
            seed = int(baseline.get("seed", 42))
            doc_keys: dict[str, list[tuple[str, str]]] = {}
            for k in common_keys:
                doc_keys.setdefault(k[0], []).append(k)
            doc_ids = sorted(doc_keys.keys())
            paired_cis = {
                f"{metric}_delta": paired_cluster_bootstrap_diff_ci(
                    [[b_map[k][metric] for k in doc_keys[d]] for d in doc_ids],
                    [[c_map[k][metric] for k in doc_keys[d]] for d in doc_ids],
                    seed=seed,
                )
                for metric in ("cer", "wer", "field_accuracy", "normalized_field_accuracy")
            }

    return {
        "baseline_id": baseline["experiment_id"],
        "candidate_id": candidate["experiment_id"],
        "baseline_model": f"{baseline['ocr_model']}@{baseline['ocr_version']}",
        "candidate_model": f"{candidate['ocr_model']}@{candidate['ocr_version']}",
        "is_paired": is_paired,
        "paired_sample_count": paired_count,
        "paired_confidence_intervals": paired_cis,
        "per_field_deltas": per_field_deltas,
        "aggregate_deltas": {
            "mean_cer_delta": _delta(b_agg, c_agg, "mean_cer"),
            "mean_wer_delta": _delta(b_agg, c_agg, "mean_wer"),
            "mean_field_accuracy_delta": _delta(b_agg, c_agg, "mean_field_accuracy"),
            "mean_normalized_field_accuracy_delta": _delta(b_agg, c_agg, "mean_normalized_field_accuracy"),
            "mean_latency_ms_delta": _delta(b_agg, c_agg, "mean_latency_ms"),
            "failure_rate_delta": _delta(b_agg, c_agg, "failure_rate"),
        },
        "per_scenario_deltas": per_scenario_deltas,
        "baseline_aggregate": b_agg,
        "candidate_aggregate": c_agg,
    }
