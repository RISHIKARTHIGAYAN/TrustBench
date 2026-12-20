"""Unit tests for deterministic synthetic KYC document generation."""

import numpy as np

from app.engines.synthetic_docs import generate_synthetic_dataset, generate_synthetic_document


def test_synthetic_document_determinism() -> None:
    doc1 = generate_synthetic_document(0, seed=42)
    doc2 = generate_synthetic_document(0, seed=42)
    assert doc1.sample_id == doc2.sample_id
    assert doc1.fields == doc2.fields
    assert doc1.ground_truth_text == doc2.ground_truth_text
    assert np.array_equal(doc1.image_bgr, doc2.image_bgr)


def test_synthetic_dataset_fields_and_ground_truth(tmp_path) -> None:
    samples = generate_synthetic_dataset(count=3, seed=7, output_dir=tmp_path)
    assert len(samples) == 3
    assert (tmp_path / "ground_truth.json").exists()
    for s in samples:
        assert s.fields["reference_number"].startswith("SYN-")
        assert s.fields["full_name"] in s.ground_truth_text
        assert (tmp_path / "images" / f"{s.sample_id}.png").exists()
