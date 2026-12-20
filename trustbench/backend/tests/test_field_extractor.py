"""Regression tests for structured OCR field extraction, adapter consistency, and evaluation."""
from __future__ import annotations

import numpy as np

from app.engines.ocr.adapters.rapidocr_adapter import RapidOCRAdapter
from app.engines.ocr.extractors.field_extractor import (
    classify_field,
    evaluate_field_extraction,
    strip_field_label,
)
from app.engines.ocr_extraction import extract_all_fields, extract_field_value


def test_extract_all_fields_six_canonical_fields() -> None:
    raw_text = "\n".join(
        [
            "Name:MayaSharma",
            "RefNo:SYN-877572-45",
            "DOB:1982-04-05",
            "Address:114SampleStreet,Jaipur",
            "Expiry: 2029-10-14",
            "Category:SYNTH_ID_CARD",
        ]
    )
    extracted = extract_all_fields(raw_text)
    assert extracted == {
        "full_name": "MayaSharma",
        "reference_number": "SYN-877572-45",
        "date_of_birth": "1982-04-05",
        "address": "114SampleStreet,Jaipur",
        "expiry_date": "2029-10-14",
        "document_category": "SYNTH_ID_CARD",
    }


def test_reference_number_variants_and_no_partial_ref_match() -> None:
    assert extract_all_fields("RefNo:SYN-877572-45")["reference_number"] == "SYN-877572-45"
    assert extract_all_fields("Ref No: SYN-877572-45")["reference_number"] == "SYN-877572-45"
    assert (
        extract_all_fields("Reference Number: SYN-877572-45")["reference_number"]
        == "SYN-877572-45"
    )
    assert strip_field_label("RefNo:SYN-877572-45", "reference_number") == "SYN-877572-45"


def test_already_clean_values_preserved() -> None:
    assert strip_field_label("MayaSharma", "full_name") == "MayaSharma"
    assert strip_field_label("SYN-877572-45", "reference_number") == "SYN-877572-45"
    assert strip_field_label("1982-04-05", "date_of_birth") == "1982-04-05"
    assert strip_field_label("114SampleStreet,Jaipur", "address") == "114SampleStreet,Jaipur"
    assert strip_field_label("2029-10-14", "expiry_date") == "2029-10-14"
    assert strip_field_label("SYNTH_ID_CARD", "document_category") == "SYNTH_ID_CARD"


def test_optional_whitespace_around_colons() -> None:
    raw_text = "\n".join(
        [
            "Name :   MayaSharma",
            "RefNo : SYN-877572-45",
            "DOB :1982-04-05",
            "Address  :  114SampleStreet,Jaipur",
            "Expiry:2029-10-14",
            "Category : SYNTH_ID_CARD",
        ]
    )
    extracted = extract_all_fields(raw_text)
    assert extracted == {
        "full_name": "MayaSharma",
        "reference_number": "SYN-877572-45",
        "date_of_birth": "1982-04-05",
        "address": "114SampleStreet,Jaipur",
        "expiry_date": "2029-10-14",
        "document_category": "SYNTH_ID_CARD",
    }


def test_empty_and_missing_fields() -> None:
    assert extract_field_value("", "full_name") == ""
    extracted = extract_all_fields("Name:\nDOB:1982-04-05")
    assert extracted["full_name"] == ""
    assert extracted["date_of_birth"] == "1982-04-05"
    assert extracted["reference_number"] == ""
    assert extracted["address"] == ""
    assert extracted["expiry_date"] == ""
    assert extracted["document_category"] == ""


def test_no_identifier_or_category_corruption() -> None:
    raw_text = "RefNo:SYN-877572-45\nCategory:SYNTH_ID_CARD\nDOB:1982-04-05"
    extracted = extract_all_fields(raw_text)
    assert extracted["reference_number"] == "SYN-877572-45"
    assert extracted["document_category"] == "SYNTH_ID_CARD"
    assert extracted["date_of_birth"] == "1982-04-05"


def test_adapter_consistency_and_ground_truth_separation() -> None:
    raw_lines = [
        "Name:MayaSharma",
        "RefNo:SYN-877572-45",
        "DOB:1982-04-05",
        "Address:114SampleStreet,Jaipur",
        "Expiry: 2029-10-14",
        "Category:SYNTH_ID_CARD",
    ]
    mock_raw_result = [([[0, 0], [10, 0], [10, 10], [0, 10]], line, 0.99) for line in raw_lines]

    adapter = RapidOCRAdapter.__new__(RapidOCRAdapter)
    adapter._version = "test"
    adapter._engine = lambda _img: (mock_raw_result, None)

    dummy_image = np.zeros((10, 10, 3), dtype=np.uint8)
    result = adapter.extract_text(dummy_image)

    assert result.success is True
    assert result.full_text == "\n".join(raw_lines)
    assert result.extracted_fields == extract_all_fields(result.full_text)
    assert result.field_classifications is None


def test_all_five_evaluation_classifications() -> None:
    assert classify_field("MayaSharma", "MayaSharma")["classification"] == "exact"
    assert classify_field("Maya  Sharma ", "Maya Sharma")["classification"] == "normalized"
    assert classify_field("Maya", "Maya Sharma")["classification"] == "partial"
    assert classify_field("", "Maya Sharma")["classification"] == "missing"
    assert classify_field("John Doe", "Maya Sharma")["classification"] == "incorrect"

    eval_result = evaluate_field_extraction(
        extracted_fields={
            "full_name": "MayaSharma",
            "reference_number": "SYN-877572-45 ",
            "date_of_birth": "1982-04",
            "address": "",
            "expiry_date": "1999-01-01",
        },
        ground_truth_fields={
            "full_name": "MayaSharma",
            "reference_number": "SYN-877572-45",
            "date_of_birth": "1982-04-05",
            "address": "114SampleStreet,Jaipur",
            "expiry_date": "2029-10-14",
        },
    )
    assert eval_result["classifications"] == {
        "exact": 1,
        "normalized": 1,
        "partial": 1,
        "missing": 1,
        "incorrect": 1,
    }
