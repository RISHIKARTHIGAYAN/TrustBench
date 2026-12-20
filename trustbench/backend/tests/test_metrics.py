"""Unit tests for CER, WER, exact match, and field-level metrics."""

from app.engines.metrics import compute_cer, compute_exact_match, compute_wer, evaluate_fields


def test_cer_and_wer_exact_and_known_edits() -> None:
    assert compute_cer("hello world", "hello world") == 0.0
    assert compute_wer("hello world", "hello world") == 0.0
    assert compute_exact_match("  hello   world \n", "hello world") is True

    # 1 substitution in 4 chars ("cat" -> "cut" is 1/3)
    assert compute_cer("cat", "cut") == round(1 / 3, 4)
    # 1 word substitution in 2 words
    assert compute_wer("hello world", "hello mars") == 0.5


def test_cer_and_wer_empty_handling() -> None:
    assert compute_cer("", "") == 0.0
    assert compute_cer("", "abc") == 1.0
    assert compute_wer("", "") == 0.0
    assert compute_wer("", "word") == 1.0
    assert compute_cer("abc", None) == 1.0


def test_field_level_evaluation() -> None:
    fields = {
        "full_name": "Aarav Sharma",
        "reference_number": "SYN-123456-78",
        "expiry_date": "2030-05-12",
    }
    extracted = "Name: Aarav Sharma\nRef No: SYN-123456-78\nExpiry: 2030-05-99"
    res = evaluate_fields(fields, extracted)
    assert res["field_exact_match_accuracy"] == round(2 / 3, 4)
    assert res["matched_fields"] == {
        "full_name": True,
        "reference_number": True,
        "expiry_date": False,
    }
