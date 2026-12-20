"""Tests for evaluation credibility: normalization, CER/WER edge cases, CIs, paired comparison, and metadata."""

from app.core.db import ExperimentStore
from app.engines.benchmark_runner import compare_experiments
from app.engines.metrics import compute_cer, compute_wer
from app.engines.normalization import (
    CASE_INSENSITIVE_POLICY,
    NormalizationPolicy,
    get_field_policy,
    normalize_with_policy,
)
from app.engines.statistics import (
    bootstrap_ci,
    cluster_bootstrap_ci,
    paired_bootstrap_diff_ci,
    paired_cluster_bootstrap_diff_ci,
)


def test_normalization_unicode_and_field_policies() -> None:
    # NFKC normalizes full-width characters
    assert normalize_with_policy("ＡＢＣ\u00a0123") == "ABC 123"
    # Case-insensitive policy
    assert normalize_with_policy("Jane   Doe", CASE_INSENSITIVE_POLICY) == "jane doe"
    # Reference number & date preserve case and delimiters
    ref_policy = get_field_policy("reference_number")
    assert ref_policy.lowercase is False
    assert normalize_with_policy("KYC-2026/001", ref_policy) == "KYC-2026/001"
    # Strip punctuation policy
    no_punct = NormalizationPolicy(lowercase=True, strip_punctuation=True)
    assert normalize_with_policy("Hello, World!", no_punct) == "hello world"


def test_cer_and_wer_edge_cases() -> None:
    assert compute_cer("", "") == 0.0
    assert compute_cer("", "abc") == 1.0
    assert compute_cer("abc", "") == 1.0
    assert compute_cer("A", "B") == 1.0
    assert compute_cer("221B Baker Street", "221B   Baker\nStreet") == 0.0
    # Combining acute accent (NFD) vs precomposed (NFC) normalized via NFKC
    assert compute_cer("José García", "Jose\u0301 Garci\u0301a") == 0.0
    # Indian name and address
    assert compute_wer("Aarav Sharma", "Aarav Sharma") == 0.0
    assert compute_wer("Flat 12B MG Road Bengaluru", "Flat 12B MG Road Mumbai") == round(1 / 5, 4)
    assert compute_wer("", "") == 0.0
    assert compute_wer("", "word") == 1.0
    assert compute_wer("221B Baker Street", "221B Baker Road") == round(1 / 3, 4)


def test_bootstrap_ci_reproducibility_and_small_samples() -> None:
    # Insufficient sample size (< 5)
    small = bootstrap_ci([0.1, 0.2, 0.3], seed=42)
    assert small["ci_low"] is None
    assert small["ci_high"] is None
    assert small["is_exploratory"] is True

    # Exploratory (5 <= n < 10)
    exp_ci = bootstrap_ci([0.1, 0.2, 0.15, 0.25, 0.3], seed=42)
    assert exp_ci["ci_low"] is not None
    assert exp_ci["is_exploratory"] is True

    # Sufficient (n >= 10) and deterministic
    vals = [0.05 * i for i in range(12)]
    ci1 = bootstrap_ci(vals, seed=99)
    ci2 = bootstrap_ci(vals, seed=99)
    assert ci1 == ci2
    assert ci1["is_exploratory"] is False
    assert ci1["ci_low"] <= ci1["mean"] <= ci1["ci_high"]


def test_paired_vs_unpaired_comparison() -> None:
    base_exp = {
        "experiment_id": "b1",
        "dataset_id": "synthetic_kyc_v1",
        "seed": 42,
        "ocr_model": "rapidocr",
        "ocr_version": "1.0",
        "aggregate_metrics": {
            "mean_cer": 0.2,
            "mean_wer": 0.3,
            "mean_field_accuracy": 0.8,
            "mean_normalized_field_accuracy": 0.85,
            "mean_latency_ms": 100.0,
            "failure_rate": 0.0,
            "per_field_breakdown": {"full_name": {"exact_rate": 0.8, "normalized_rate": 0.9}},
        },
        "per_scenario_metrics": {},
    }
    cand_exp = {
        **base_exp,
        "experiment_id": "c1",
        "aggregate_metrics": {
            **base_exp["aggregate_metrics"],
            "mean_cer": 0.1,
            "per_field_breakdown": {"full_name": {"exact_rate": 0.9, "normalized_rate": 0.95}},
        },
    }
    rows_b = [
        {
            "sample_id": f"s{i}",
            "scenario_name": "original",
            "success": True,
            "cer": 0.2,
            "wer": 0.3,
            "field_accuracy": 0.8,
            "normalized_field_accuracy": 0.85,
        }
        for i in range(6)
    ]
    rows_c = [
        {
            "sample_id": f"s{i}",
            "scenario_name": "original",
            "success": True,
            "cer": 0.1,
            "wer": 0.2,
            "field_accuracy": 0.9,
            "normalized_field_accuracy": 0.95,
        }
        for i in range(6)
    ]
    paired = compare_experiments(base_exp, cand_exp, baseline_results=rows_b, candidate_results=rows_c)
    assert paired["is_paired"] is True
    assert paired["paired_sample_count"] == 6
    assert paired["per_field_deltas"]["full_name"]["exact_rate_delta"] == 0.1
    assert paired["paired_confidence_intervals"]["cer_delta"]["mean"] == -0.1

    # Unpaired when seed differs
    cand_unpaired = {**cand_exp, "seed": 99}
    unpaired = compare_experiments(
        base_exp, cand_unpaired, baseline_results=rows_b, candidate_results=rows_c
    )
    assert unpaired["is_paired"] is False
    assert unpaired["paired_sample_count"] == 0


def test_metadata_persistence_and_historical_compat(tmp_path) -> None:
    db_file = tmp_path / "credibility.db"
    store = ExperimentStore(db_file)
    exp = {
        "experiment_id": "exp-meta-1",
        "dataset_id": "synthetic_kyc_v1",
        "dataset_version": "1.0.0",
        "ocr_model": "rapidocr",
        "ocr_version": "1.4.4",
        "software_version": "0.1.0",
        "evaluation_version": "1.1.0",
        "normalization_config": {"unicode_form": "NFKC"},
        "execution_config": {"sample_count": 3, "seed": 42},
        "seed": 42,
        "created_at": "2026-12-18T00:00:00Z",
        "sample_count": 3,
        "success_count": 3,
        "failure_count": 0,
        "scenarios": [],
        "aggregate_metrics": {},
        "per_scenario_metrics": {},
    }
    store.save_experiment(exp, [])
    loaded = store.get_experiment("exp-meta-1")
    assert loaded is not None
    assert loaded["experiment_id"] == "exp-meta-1"


def test_cluster_bootstrap_suppresses_two_documents_and_supports_ten() -> None:
    # 2 documents x 7 scenarios = 14 observations -> MUST be suppressed (n_clusters=2 < 5)
    two_docs = [[0.1] * 7, [0.2] * 7]
    res2 = cluster_bootstrap_ci(two_docs, seed=42)
    assert res2["n_clusters"] == 2
    assert res2["n_observations"] == 14
    assert res2["ci_low"] is None
    assert res2["ci_high"] is None
    assert res2["is_exploratory"] is True

    # 10 documents x 3 scenarios = 30 observations -> non-exploratory CI
    ten_docs = [[0.05 * i, 0.05 * i + 0.01, 0.05 * i + 0.02] for i in range(10)]
    res10_a = cluster_bootstrap_ci(ten_docs, seed=42)
    res10_b = cluster_bootstrap_ci(ten_docs, seed=42)
    assert res10_a == res10_b
    assert res10_a["n_clusters"] == 10
    assert res10_a["n_observations"] == 30
    assert res10_a["is_exploratory"] is False
    assert res10_a["ci_low"] <= res10_a["mean"] <= res10_a["ci_high"]

    # Paired cluster diff CI
    cand_docs = [[v - 0.02 for v in cl] for cl in ten_docs]
    diff_ci = paired_cluster_bootstrap_diff_ci(ten_docs, cand_docs, seed=42)
    assert diff_ci["mean"] == -0.02
    assert diff_ci["ci_low"] == -0.02
    assert diff_ci["ci_high"] == -0.02
