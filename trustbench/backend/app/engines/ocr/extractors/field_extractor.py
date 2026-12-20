"""Template-aware structured OCR field extraction.

Extracts and classifies KYC document fields from raw OCR output.
Preserves the original OCR output never uses ground truth to generate predictions.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional


def normalize_text(text: Optional[str]) -> str:
    """Normalize text by collapsing consecutive whitespace and stripping.

    Policy: collapse consecutive whitespace (spaces, newlines, tabs) into a single space,
    strip leading and trailing whitespace. Do NOT remove internal spaces that are part of
    the actual field value (e.g. between first and last name, or in address numbers/street).
    """
    if not text:
        return ""
    # Collapse any run of whitespace characters (space, tab, newline) into a single space
    return re.sub(r"\s+", " ", text).strip()


# Known field label alternatives, ordered with more specific/longer alternatives
# first to avoid partial matching (e.g., "RefNo" before "Ref").
_FIELD_LABELS: dict[str, list[str]] = {
    "full_name": ["Name of", "Full Name", "full_name", "Name"],
    "reference_number": [
        "Reference Number",
        "Reference No",
        "reference_number",
        "RefNo",
        "Ref_No",
        "Ref No",
        "reference",
        "Ref",
    ],
    "date_of_birth": ["Date of Birth", "date_of_birth", "DOB", "dob"],
    "address": ["Address", "address", "Addr"],
    "expiry_date": ["Expiration", "expiry_date", "Expiry", "Exp"],
    "document_category": ["Doc Category", "document_category", "Category"],
}


def get_template_patterns() -> dict[str, str]:
    """Return compiled-ready regex patterns for extracting each field's value.

    Matches labels only at the start of a line/field, handles optional
    whitespace around colons, and captures the value in group(1).
    """
    patterns: dict[str, str] = {}
    for field_name, labels in _FIELD_LABELS.items():
        alts = "|".join(re.escape(lbl) for lbl in labels)
        patterns[field_name] = rf"(?im)^[ \t]*(?:{alts})[ \t]*:[ \t]*([^\n\r]*)"
    return patterns


def strip_field_label(text: str, field_name: str) -> str:
    """Remove known field label prefixes from the start of extracted text.

    Strips common label patterns like 'Name:', 'RefNo:', 'Ref No:', 'DOB:',
    'Address:', etc. from the beginning of the extracted value text.

    Args:
        text: The extracted text that may contain a field label prefix.
        field_name: The name of the field to strip the label from.

    Returns:
        The text with the field label prefix removed, after normalization.
    """
    if not text:
        return ""
    labels = _FIELD_LABELS.get(field_name, [])
    if labels:
        alts = "|".join(re.escape(lbl) for lbl in labels)
        text = re.sub(rf"^\s*(?:{alts})\s*:\s*", "", text, flags=re.IGNORECASE)
    return normalize_text(text)
def evaluate_field_extraction(
    extracted_fields: Dict[str, str],
    ground_truth_fields: Dict[str, str],
) -> dict[str, Any]:
    """Evaluate extraction quality across multiple KYC fields.

    For each field, classifies as exact/normalized/partial/missing/incorrect
    and computes aggregate metrics.

    Returns dict with per-field results and aggregate metrics.
    """
    field_results: dict[str, dict[str, Any]] = {}
    classifications: dict[str, int] = {"exact": 0, "normalized": 0, "partial": 0, "missing": 0, "incorrect": 0}
    total_fields = 0

    for field_name in set(list(extracted_fields.keys()) + list(ground_truth_fields.keys())):
        extracted_val = extracted_fields.get(field_name)
        ground_truth_val = ground_truth_fields.get(field_name)
        total_fields += 1

        # Strip field labels from both extracted and ground truth values
        # without collapsing whitespace so classify_field can distinguish exact vs normalized
        labels = _FIELD_LABELS.get(field_name, [])
        if labels:
            alts = "|".join(re.escape(lbl) for lbl in labels)
            label_re = rf"^[ \t]*(?:{alts})[ \t]*:[ \t]*"
            ext_stripped = re.sub(label_re, "", extracted_val, flags=re.IGNORECASE) if extracted_val else ""
            gt_stripped = re.sub(label_re, "", ground_truth_val, flags=re.IGNORECASE) if ground_truth_val else ""
        else:
            ext_stripped = extracted_val or ""
            gt_stripped = ground_truth_val or ""

        result = classify_field(ext_stripped, gt_stripped)
        field_results[field_name] = result
        if result["classification"] in classifications:
            classifications[result["classification"]] += 1
        else:
            classifications[result["classification"]] = 1

    # Compute accuracy metrics
    exact_or_better = classifications["exact"] + classifications["normalized"] + classifications["partial"]
    accuracy = round(exact_or_better / total_fields, 4) if total_fields > 0 else 0.0
    exact_rate = round(classifications["exact"] / total_fields, 4) if total_fields > 0 else 0.0

    coverage = round(
        (classifications["exact"] + classifications["normalized"] + classifications["partial"] + classifications["missing"]) / total_fields, 4
    ) if total_fields > 0 else 0.0

    incorrect_rate = round(classifications["incorrect"] / total_fields, 4) if total_fields > 0 else 0.0

    return {
        "field_results": field_results,
        "total_fields": total_fields,
        "classifications": classifications,
        "accuracy": accuracy,  # exact + normalized + partial
        "exact_rate": exact_rate,
        "partial_rate": round(classifications["partial"] / total_fields, 4) if total_fields > 0 else 0.0,
        "missing_rate": round(classifications["missing"] / total_fields, 4) if total_fields > 0 else 0.0,
        "incorrect_rate": incorrect_rate,
        "coverage": coverage,
    }
def classify_field(
    extracted: Optional[str],
    ground_truth: Optional[str],
) -> dict[str, Any]:
    """Classify a single field's extraction quality.

    Returns a dict with classification keys:
    - classification: "exact" | "normalized" | "partial" | "missing" | "incorrect"
    - extracted_normalized: the normalized extracted text
    - ground_truth_normalized: the normalized ground truth text
    - match_confidence: float in [0, 1] representing match strength
    - details: additional diagnostic information
    """
    ext_norm = normalize_text(extracted)
    gt_norm = normalize_text(ground_truth)

    # Missing: no text extracted at all
    if not ext_norm and not gt_norm:
        return {
            "classification": "missing",
            "extracted_normalized": "",
            "ground_truth_normalized": "",
            "match_confidence": 0.0,
            "details": "Both extracted and ground truth are empty",
        }
    if not ext_norm and gt_norm:
        return {
            "classification": "missing",
            "extracted_normalized": "",
            "ground_truth_normalized": gt_norm,
            "match_confidence": 0.0,
            "details": "Field missing in OCR output",
        }
    if ext_norm and not gt_norm:
        # Ground truth not defined; treat as incorrect/unavailable
        return {
            "classification": "incorrect",
            "extracted_normalized": ext_norm,
            "ground_truth_normalized": "",
            "match_confidence": 0.0,
            "details": "No ground truth reference available",
        }

    # Exact match (raw strings identical) vs normalized match (identical after whitespace normalization)
    if extracted == ground_truth:
        return {
            "classification": "exact",
            "extracted_normalized": ext_norm,
            "ground_truth_normalized": gt_norm,
            "match_confidence": 1.0,
            "details": "Exact match",
        }
    if ext_norm == gt_norm:
        return {
            "classification": "normalized",
            "extracted_normalized": ext_norm,
            "ground_truth_normalized": gt_norm,
            "match_confidence": 1.0,
            "details": "Exact match after whitespace normalization",
        }

    # Check for partial match: extracted text is a substring of ground truth or vice versa
    if ext_norm in gt_norm or gt_norm in ext_norm:
        # Partial - determine which is subset
        if len(ext_norm) <= len(gt_norm) and ext_norm in gt_norm:
            return {
                "classification": "partial",
                "extracted_normalized": ext_norm,
                "ground_truth_normalized": gt_norm,
                "match_confidence": len(ext_norm) / len(gt_norm),
                "details": "Extracted value is subset of ground truth",
            }
        else:
            return {
                "classification": "partial",
                "extracted_normalized": ext_norm,
                "ground_truth_normalized": gt_norm,
                "match_confidence": len(gt_norm) / len(ext_norm),
                "details": "Ground truth is subset of extracted value",
            }

    # Check if extracted value shares significant overlap with ground truth
    # using word-level intersection
    ext_words = set(ext_norm.split())
    gt_words = set(gt_norm.split())

    if ext_words and gt_words:
        intersection = ext_words & gt_words
        union = ext_words | gt_words
        jaccard = len(intersection) / len(union) if union else 0.0

        if jaccard >= 0.5:
            # Significant word-level overlap - classify as partial
            return {
                "classification": "partial",
                "extracted_normalized": ext_norm,
                "ground_truth_normalized": gt_norm,
                "match_confidence": jaccard,
                "details": f"Jaccard similarity {jaccard:.2f} indicates partial match",
            }

    # No meaningful match - incorrect
    return {
        "classification": "incorrect",
        "extracted_normalized": ext_norm,
        "ground_truth_normalized": gt_norm,
        "match_confidence": 0.0,
        "details": "Extracted value does not match ground truth",
    }