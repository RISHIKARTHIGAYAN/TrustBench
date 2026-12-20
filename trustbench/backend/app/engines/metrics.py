"""OCR and field-level evaluation metrics.

Normalization Policy:
- Collapse consecutive whitespace (spaces, newlines, tabs) into a single space.
- Strip leading and trailing whitespace.
- Preserve case by default so casing errors are not hidden.
"""

from typing import Sequence

from app.engines.normalization import DEFAULT_POLICY, NormalizationPolicy, normalize_with_policy


def normalize_text(text: str | None, policy: NormalizationPolicy = DEFAULT_POLICY) -> str:
    """Normalize text using NFKC + whitespace collapsing by default."""
    return normalize_with_policy(text, policy)


def _levenshtein_distance(seq_a: Sequence[str], seq_b: Sequence[str]) -> int:
    """Compute Levenshtein edit distance (substitutions + deletions + insertions)."""
    len_a, len_b = len(seq_a), len(seq_b)
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a

    prev = list(range(len_b + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(curr[j - 1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_cer(reference: str | None, hypothesis: str | None) -> float:
    """Compute Character Error Rate: edit_distance(ref_chars, hyp_chars) / len(ref_chars)."""
    ref_norm = normalize_text(reference)
    hyp_norm = normalize_text(hypothesis)
    if len(ref_norm) == 0:
        return 0.0 if len(hyp_norm) == 0 else 1.0
    edits = _levenshtein_distance(list(ref_norm), list(hyp_norm))
    return round(edits / len(ref_norm), 4)


def compute_wer(reference: str | None, hypothesis: str | None) -> float:
    """Compute Word Error Rate: edit_distance(ref_words, hyp_words) / len(ref_words)."""
    ref_words = normalize_text(reference).split()
    hyp_words = normalize_text(hypothesis).split()
    if len(ref_words) == 0:
        return 0.0 if len(hyp_words) == 0 else 1.0
    edits = _levenshtein_distance(ref_words, hyp_words)
    return round(edits / len(ref_words), 4)


def compute_exact_match(reference: str | None, hypothesis: str | None) -> bool:
    """Return True if normalized reference and hypothesis match exactly."""
    return normalize_text(reference) == normalize_text(hypothesis)


def evaluate_fields(
    expected_fields: dict[str, str],
    extracted_text: str | None,
) -> dict[str, float | dict[str, bool]]:
    """Evaluate field-level exact-match presence in extracted OCR text.

    A field is counted as matched if its normalized value appears in the
    normalized extracted text.
    """
    if not expected_fields:
        return {
            "field_exact_match_accuracy": 0.0,
            "field_coverage": 0.0,
            "matched_fields": {},
        }

    norm_text = normalize_text(extracted_text)
    matched: dict[str, bool] = {}
    hits = 0
    for key, val in expected_fields.items():
        norm_val = normalize_text(val)
        is_hit = bool(norm_val) and (norm_val in norm_text)
        matched[key] = is_hit
        if is_hit:
            hits += 1

    accuracy = round(hits / len(expected_fields), 4)
    return {
        "field_exact_match_accuracy": accuracy,
        "field_coverage": accuracy,
        "matched_fields": matched,
    }
