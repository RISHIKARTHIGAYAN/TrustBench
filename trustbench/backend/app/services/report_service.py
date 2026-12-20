"""Benchmark reporting and export service (PDF, CSV, JSON)."""

import csv
from datetime import datetime, timezone
import io
from typing import Any


EXPORT_SCHEMA_VERSION = "1.0.0"
MAX_EXPORT_SAMPLES = 1000


def _fmt_pct(val: float | None, digits: int = 1) -> str:
    if val is None:
        return "N/A"
    return f"{val * 100:.{digits}f}%"


def _fmt_num(val: float | None, digits: int = 4) -> str:
    if val is None:
        return "N/A"
    return f"{val:.{digits}f}"


def _fmt_ms(val: float | None) -> str:
    if val is None:
        return "N/A"
    return f"{val:.1f} ms"


def _csv_safe(value: Any) -> str:
    """Prevent CSV formula injection in spreadsheet applications."""
    if value is None:
        return ""
    text = str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _pdf_escape(text: str) -> str:
    """Escape special characters for PDF literal strings."""
    cleaned = text.encode("latin-1", errors="replace").decode("latin-1")
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


class _SimplePdfBuilder:
    """Lightweight deterministic PDF 1.4 generator using standard Type1 Helvetica fonts."""

    def __init__(self, experiment_id: str) -> None:
        self.experiment_id = experiment_id
        self.pages: list[list[str]] = [[]]
        self.y = 740

    def _new_page(self) -> None:
        self.pages.append([])
        self.y = 740

    def _ensure_space(self, needed: int = 24) -> None:
        if self.y - needed < 60:
            self._new_page()

    def add_heading(self, text: str, size: int = 14) -> None:
        self._ensure_space(size + 14)
        self.pages[-1].append(
            f"BT /F2 {size} Tf 50 {self.y} Td ({_pdf_escape(text)}) Tj ET"
        )
        self.y -= size + 8

    def add_line(self, text: str, size: int = 10, bold: bool = False) -> None:
        self._ensure_space(size + 6)
        font = "/F2" if bold else "/F1"
        self.pages[-1].append(
            f"BT {font} {size} Tf 50 {self.y} Td ({_pdf_escape(text)}) Tj ET"
        )
        self.y -= size + 5

    def add_spacer(self, pts: int = 8) -> None:
        self.y -= pts

    def build(self) -> bytes:
        total_pages = len(self.pages)
        # Add footer to each page
        for idx, ops in enumerate(self.pages, start=1):
            footer = (
                f"TrustBench | {self.experiment_id} | "
                f"Synthetic benchmark — not production KYC validation | Page {idx} of {total_pages}"
            )
            ops.append(f"BT /F1 8 Tf 50 32 Td ({_pdf_escape(footer)}) Tj ET")

        objects: list[bytes] = []
        # 1: Catalog, 2: Pages, 3: F1 Helvetica, 4: F2 Helvetica-Bold
        page_obj_nums = [5 + i * 2 for i in range(total_pages)]
        kids_str = " ".join(f"{n} 0 R" for n in page_obj_nums)

        objects.append(b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
        objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{kids_str}] /Count {total_pages} >>\nendobj\n".encode("latin-1"))
        objects.append(b"3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
        objects.append(b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>\nendobj\n")

        for i, ops in enumerate(self.pages):
            page_num = 5 + i * 2
            content_num = page_num + 1
            stream_data = "\n".join(ops).encode("latin-1")
            objects.append(
                f"{page_num} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_num} 0 R >>\nendobj\n".encode("latin-1")
            )
            objects.append(
                f"{content_num} 0 obj\n<< /Length {len(stream_data)} >>\nstream\n".encode("latin-1")
                + stream_data
                + b"\nendstream\nendobj\n"
            )

        buf = io.BytesIO()
        buf.write(b"%PDF-1.4\n")
        offsets: list[int] = [0]
        for obj in objects:
            offsets.append(buf.tell())
            buf.write(obj)

        xref_pos = buf.tell()
        buf.write(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
        buf.write(b"0000000000 65535 f \n")
        for off in offsets[1:]:
            buf.write(f"{off:010d} 00000 n \n".encode("latin-1"))
        buf.write(
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1")
        )
        return buf.getvalue()


def build_experiment_pdf(experiment: dict[str, Any]) -> bytes:
    """Generate a reproducible PDF benchmark report for a persisted experiment."""
    exp_id = experiment["experiment_id"]
    agg = experiment.get("aggregate_metrics", {})
    per_scenario = experiment.get("per_scenario_metrics", {})
    per_field = agg.get("per_field_breakdown") or {}

    pdf = _SimplePdfBuilder(exp_id)
    pdf.add_heading("TrustBench — OCR Reliability Benchmark Report", size=16)
    pdf.add_line(f"Experiment ID: {exp_id}", bold=True)
    pdf.add_line(f"Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}")
    pdf.add_line(f"Dataset: {experiment.get('dataset_id')} (v{experiment.get('dataset_version')})")
    pdf.add_line(f"OCR Engine: {experiment.get('ocr_model')} ({experiment.get('ocr_version')})")
    pdf.add_line(
        f"Evaluation Version: {experiment.get('evaluation_version') or 'N/A'} | "
        f"Samples: {experiment.get('sample_count')} | Seed: {experiment.get('seed')}"
    )
    pdf.add_spacer(10)

    pdf.add_heading("1. Executive Summary", size=13)
    pdf.add_line(f"Mean CER (lower is better): {_fmt_num(agg.get('mean_cer'))}")
    pdf.add_line(f"Mean WER (lower is better): {_fmt_num(agg.get('mean_wer'))}")
    pdf.add_line(f"Exact Field Accuracy: {_fmt_pct(agg.get('mean_field_accuracy'))}")
    pdf.add_line(f"Normalized Field Accuracy: {_fmt_pct(agg.get('mean_normalized_field_accuracy'))}")
    pdf.add_line(f"Field Coverage: {_fmt_pct(agg.get('mean_field_coverage'))}")
    pdf.add_line(f"OCR Failure Rate: {_fmt_pct(agg.get('failure_rate'))}")
    pdf.add_line(f"Mean Inference Latency: {_fmt_ms(agg.get('mean_latency_ms'))}")
    pdf.add_spacer(10)

    pdf.add_heading("2. Scenario-Level Analysis", size=13)
    if not per_scenario:
        pdf.add_line("No scenario-level metrics recorded.")
    else:
        pdf.add_line("Scenario | n | CER | WER | Exact Acc | Norm Acc | Failure", bold=True)
        for name, m in per_scenario.items():
            pdf.add_line(
                f"{name} | {m.get('sample_count', 0)} | {_fmt_num(m.get('mean_cer'))} | "
                f"{_fmt_num(m.get('mean_wer'))} | {_fmt_pct(m.get('mean_field_accuracy'))} | "
                f"{_fmt_pct(m.get('mean_normalized_field_accuracy'))} | {_fmt_pct(m.get('failure_rate'))}"
            )
    pdf.add_spacer(10)

    pdf.add_heading("3. Field-Level Breakdown", size=13)
    if not per_field:
        pdf.add_line("No field-level breakdown recorded.")
    else:
        pdf.add_line("Field | Exact | Norm | Partial | Missing | Incorrect | Exact Rate", bold=True)
        for fname, b in per_field.items():
            pdf.add_line(
                f"{fname} | {b.get('exact', 0)} | {b.get('normalized', 0)} | "
                f"{b.get('partial', 0)} | {b.get('missing', 0)} | {b.get('incorrect', 0)} | "
                f"{_fmt_pct(b.get('exact_rate'))}"
            )
    pdf.add_spacer(10)

    pdf.add_heading("4. Methodology & Limitations", size=13)
    if (experiment.get("sample_count") or 0) < 30:
        pdf.add_line(
            f"Small-sample caution: {experiment.get('sample_count')} samples evaluated; "
            "treat differences as directional indicators only."
        )
    pdf.add_line(
        "Synthetic documents are used for controlled degradation benchmarking and do not "
        "constitute real-world production KYC validation."
    )
    return pdf.build()


def build_experiment_csv(
    experiment: dict[str, Any],
    results: list[dict[str, Any]],
    scope: str = "scenarios",
) -> str:
    """Generate UTF-8 CSV export for summary, scenarios, fields, or samples."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    exp_id = experiment["experiment_id"]

    if scope == "summary":
        agg = experiment.get("aggregate_metrics", {})
        writer.writerow([
            "experiment_id", "dataset_id", "dataset_version", "ocr_model",
            "sample_count", "success_count", "failure_count",
            "mean_cer", "mean_wer", "mean_field_accuracy",
            "mean_normalized_field_accuracy", "mean_field_coverage",
            "failure_rate", "mean_latency_ms", "created_at",
        ])
        writer.writerow([
            _csv_safe(exp_id),
            _csv_safe(experiment.get("dataset_id")),
            _csv_safe(experiment.get("dataset_version")),
            _csv_safe(experiment.get("ocr_model")),
            experiment.get("sample_count", 0),
            experiment.get("success_count", 0),
            experiment.get("failure_count", 0),
            agg.get("mean_cer", ""),
            agg.get("mean_wer", ""),
            agg.get("mean_field_accuracy", ""),
            agg.get("mean_normalized_field_accuracy", ""),
            agg.get("mean_field_coverage", ""),
            agg.get("failure_rate", ""),
            agg.get("mean_latency_ms", ""),
            _csv_safe(experiment.get("created_at")),
        ])
    elif scope == "fields":
        per_field = (experiment.get("aggregate_metrics") or {}).get("per_field_breakdown") or {}
        writer.writerow([
            "experiment_id", "field_name", "exact", "normalized",
            "partial", "missing", "incorrect", "exact_rate", "normalized_rate",
        ])
        for fname, b in per_field.items():
            writer.writerow([
                _csv_safe(exp_id),
                _csv_safe(fname),
                b.get("exact", 0),
                b.get("normalized", 0),
                b.get("partial", 0),
                b.get("missing", 0),
                b.get("incorrect", 0),
                b.get("exact_rate", ""),
                b.get("normalized_rate", ""),
            ])
    elif scope == "samples":
        writer.writerow([
            "experiment_id", "sample_id", "scenario_name", "success",
            "cer", "wer", "exact_match", "field_accuracy",
            "normalized_field_accuracy", "field_coverage", "latency_ms", "error",
        ])
        for row in results[:MAX_EXPORT_SAMPLES]:
            writer.writerow([
                _csv_safe(exp_id),
                _csv_safe(row.get("sample_id")),
                _csv_safe(row.get("scenario_name")),
                row.get("success"),
                row.get("cer", ""),
                row.get("wer", ""),
                row.get("exact_match"),
                row.get("field_accuracy", ""),
                row.get("normalized_field_accuracy", ""),
                row.get("field_coverage", ""),
                row.get("latency_ms", ""),
                _csv_safe(row.get("error")),
            ])
    else:
        # Default: scenarios
        per_scenario = experiment.get("per_scenario_metrics", {})
        writer.writerow([
            "experiment_id", "scenario_name", "sample_count", "success_count",
            "failure_rate", "mean_cer", "mean_wer", "mean_field_accuracy",
            "mean_normalized_field_accuracy", "mean_field_coverage", "mean_latency_ms",
        ])
        for sname, m in per_scenario.items():
            writer.writerow([
                _csv_safe(exp_id),
                _csv_safe(sname),
                m.get("sample_count", 0),
                m.get("success_count", 0),
                m.get("failure_rate", ""),
                m.get("mean_cer", ""),
                m.get("mean_wer", ""),
                m.get("mean_field_accuracy", ""),
                m.get("mean_normalized_field_accuracy", ""),
                m.get("mean_field_coverage", ""),
                m.get("mean_latency_ms", ""),
            ])

    return buf.getvalue()


def build_experiment_json(experiment: dict[str, Any], results: list[dict[str, Any]]) -> dict[str, Any]:
    """Generate versioned machine-readable JSON export for a persisted experiment."""
    return {
        "export_schema_version": EXPORT_SCHEMA_VERSION,
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "experiment": {
            "experiment_id": experiment["experiment_id"],
            "dataset_id": experiment.get("dataset_id"),
            "dataset_version": experiment.get("dataset_version"),
            "ocr_model": experiment.get("ocr_model"),
            "ocr_version": experiment.get("ocr_version"),
            "software_version": experiment.get("software_version"),
            "evaluation_version": experiment.get("evaluation_version"),
            "seed": experiment.get("seed"),
            "created_at": experiment.get("created_at"),
            "sample_count": experiment.get("sample_count"),
            "success_count": experiment.get("success_count"),
            "failure_count": experiment.get("failure_count"),
        },
        "aggregate_metrics": experiment.get("aggregate_metrics"),
        "per_scenario_metrics": experiment.get("per_scenario_metrics"),
        "samples": results[:MAX_EXPORT_SAMPLES],
        "samples_truncated": len(results) > MAX_EXPORT_SAMPLES,
    }
