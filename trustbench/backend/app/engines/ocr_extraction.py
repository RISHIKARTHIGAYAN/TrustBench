"""Structured OCR field extraction for synthetic KYC document layouts.

Provides template-aware extraction of known fields from OCR results,
separating predicted values from ground truth, and reporting precise
match metrics (exact, partial, missing, incorrect) per field.

Normalization Policy:
- Collapse consecutive whitespace (spaces, newlines, tabs) into a single space
- Strip leading and trailing whitespace
- Preserve case by default so casing errors are not hidden
- Do NOT hide incorrect values behind normalization
"""
from __future__ import annotations
import re
from typing import Any, Dict, Optional

from app.engines.ocr.extractors.field_extractor import (
    get_template_patterns,
    normalize_text,
    strip_field_label,
)



def extract_field_value(
    full_text: str,
    field_name: str,
    *,
    template_patterns: Optional[Dict[str, str]] = None,
) -> str:
    """Extract a specific field value from OCR full text.

    Uses template-aware pattern matching for synthetic document layouts.
    If no template patterns are provided, falls back to simple substring search.

    Args:
        full_text: The complete OCR-extracted text.
        field_name: The name of the field to extract (e.g. "full_name").
        template_patterns: Optional dict of field_name -> regex pattern for
            template-aware extraction. When provided, uses pattern matching
            rather than simple substring search.

    Returns:
        The extracted value normalized via normalize_text(), or empty string
        if the field cannot be found.
    """
    if not full_text:
        return ""

    text = full_text

    # Use template-aware pattern if available
    if template_patterns and field_name in template_patterns:
        pattern = template_patterns[field_name]
        match = re.search(pattern, text)
        if match:
            value = match.group(1) if match.lastindex and match.lastindex >= 1 else match.group(0)
            return normalize_text(value)

    # Fallback: search for "KEY: VALUE" pattern common in synthetic documents
    # Look for field_name followed by colon and value
    patterns = [
        rf"{field_name}[:\s]+([^\n]*)",
        rf"{field_name}[:\s]*([^\n\r]*)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            extracted_val = normalize_text(match.group(1))
            # Strip any remaining field label prefix from the extracted value
            extracted_val = strip_field_label(extracted_val, field_name)
            return extracted_val

    # Final fallback: check if field_name appears as a standalone token
    # and return the next line/segment as the value
    lines = text.split("\n")
    for i, line in enumerate(lines):
        line_norm = normalize_text(line).lower()
        if field_name.lower() in line_norm:
            # Try to get value from same line after colon
            if ":" in line:
                after_colon = line.split(":", 1)[1].strip()
                if after_colon:
                    return normalize_text(after_colon)
            # Otherwise return empty - field present but no value after colon
            return ""

    return ""


def extract_all_fields(
    full_text: str,
    template_type: str = "synthetic_kyc",
) -> Dict[str, str]:
    """Extract all standard KYC fields from OCR full text.

    Supports template-aware extraction for synthetic document layouts.
    The synthetic_kyc template expects fields formatted as:
        "Field Name: Value" on separate or same lines.

    Args:
        full_text: The complete OCR-extracted text.
        template_type: Type of document layout template. Currently supports:
            - "synthetic_kyc": Standard synthetic KYC document format

    Returns:
        Dict mapping field names to extracted (normalized) values.
        Missing fields will have empty string values.
    """
    # Template patterns for synthetic KYC document layout (sourced from field_extractor)
    templates: Dict[str, Dict[str, str]] = {
        "synthetic_kyc": get_template_patterns(),
    }

    t = templates.get(template_type, templates["synthetic_kyc"])
    results: Dict[str, str] = {}

    for field_name in [
        "full_name",
        "reference_number",
        "date_of_birth",
        "address",
        "expiry_date",
        "document_category",
    ]:
        results[field_name] = extract_field_value(full_text, field_name, template_patterns=t)

    return results


def compute_field_match_metrics(
    predicted: Dict[str, str],
    ground_truth: Dict[str, str],
) -> Dict[str, Any]:
    """Compute per-field match metrics comparing predicted vs ground truth.

    Reports for each field:
    - exact: True if predicted exactly matches ground truth (after normalization)
    - partial: True if predicted is a substring of ground truth or vice versa
    - missing: True if predicted value is empty (field not found in OCR)
    - incorrect: True if predicted value is non-empty but does not match ground truth
    - predicted: The predicted value (normalized)
    - ground_truth: The ground truth value (normalized)

    Args:
        predicted: Dict of field_name -> predicted value from OCR extraction
        ground_truth: Dict of field_name -> ground truth value

    Returns:
        Dict with per-field metrics and summary statistics.
    """
    field_results: Dict[str, Dict[str, Any]] = {}
    total = len(ground_truth)
    exact_matches = 0
    partial_matches = 0
    missing_count = 0
    incorrect_count = 0

    all_field_names = set(predicted.keys()) | set(ground_truth.keys())

    for field_name in sorted(all_field_names):
        pred = predicted.get(field_name, "")
        gt = ground_truth.get(field_name, "")

        # Strip field labels from both predicted and ground truth values
        # before normalization for fair comparison
        pred_norm = strip_field_label(pred, field_name)
        gt_norm = strip_field_label(gt, field_name)

        pred_norm = normalize_text(pred_norm)
        gt_norm = normalize_text(gt_norm)

        is_exact = pred_norm == gt_norm
        is_partial = bool(pred_norm) and bool(gt_norm) and (
            pred_norm in gt_norm or gt_norm in pred_norm
        )
        is_missing = not bool(pred_norm) and bool(gt_norm)
        is_incorrect = bool(pred_norm) and bool(gt_norm) and not is_exact

        # Count metrics
        if is_exact:
            exact_matches += 1
        if is_partial and not is_exact:
            partial_matches += 1
        if is_missing:
            missing_count += 1
        if is_incorrect:
            incorrect_count += 1

        field_results[field_name] = {
            "exact": is_exact,
            "partial": is_partial,
            "missing": is_missing,
            "incorrect": is_incorrect,
            "predicted": pred_norm,
            "ground_truth": gt_norm,
        }

    summary = {
        "total_fields": total,
        "exact_matches": exact_matches,
        "partial_matches": partial_matches,
        "missing_count": missing_count,
        "incorrect_count": incorrect_count,
        "exact_match_accuracy": round(exact_matches / total, 4) if total > 0 else 1.0,
        "field_coverage": round((exact_matches + partial_matches) / total, 4) if total > 0 else 1.0,
    }

    return {"field_results": field_results, "summary": summary}


def analyze_ocr_extraction(
    ocr_result: Any,
    ground_truth_fields: Dict[str, str],
    *,
    template_type: str = "synthetic_kyc",
) -> Dict[str, Any]:
    """Full OCR extraction analysis pipeline.

    Extracts fields from OCR result, computes match metrics against ground truth,
    and returns a comprehensive analysis suitable for reporting and benchmarking.

    Args:
        ocr_result: OCRResult object with .full_text attribute (or any object
            that has .full_text as a string attribute).
        ground_truth_fields: Dict of field_name -> expected value for comparison.
        template_type: Template type for field extraction (default: "synthetic_kyc").

    Returns:
        Dict with:
        - "full_text": The raw OCR full text
        - "predicted_fields": Dict of field_name -> extracted value
        - "field_metrics": Per-field match metrics (exact, partial, missing, incorrect)
        - "summary": Summary statistics (exact_match_accuracy, field_coverage, etc.)
        - "extraction_success": Whether extraction completed without errors
    """
    # Get full text from OCR result
    full_text = getattr(ocr_result, "full_text", str(ocr_result)) if hasattr(ocr_result, "full_text") else str(ocr_result)

    # Extract predicted fields
    predicted_fields = extract_all_fields(full_text, template_type=template_type)

    # Compute match metrics
    metrics = compute_field_match_metrics(predicted_fields, ground_truth_fields)

    return {
        "full_text": full_text,
        "predicted_fields": predicted_fields,
        "field_metrics": metrics["field_results"],
        "summary": metrics["summary"],
        "extraction_success": True
    }