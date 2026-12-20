# TrustBench OCR Benchmarking Guide

## OCR Adapter Architecture
TrustBench defines a pluggable `OCRAdapter` interface (`app/engines/ocr/base.py`) returning normalized `OCRResult` objects (model name, version, full text, bounding boxes, confidence scores, latency).
The initial genuine adapter is `RapidOCRAdapter` (`rapidocr-onnxruntime`), which runs PaddleOCR ONNX models on CPU without requiring PyTorch or PaddlePaddle C++ runtimes.

## Synthetic Dataset Generation
Generate deterministic fictional KYC-style documents:
```python
from pathlib import Path
from app.engines.synthetic_docs import generate_synthetic_dataset

samples = generate_synthetic_dataset(count=5, seed=42, output_dir=Path("datasets/synth_v1"))
```

## Interpreting CER and WER
- **CER (Character Error Rate)**: `(substitutions + deletions + insertions) / reference_chars`. Lower is better (`0.0` = exact character match).
- **WER (Word Error Rate)**: `(substitutions + deletions + insertions) / reference_words`. Lower is better.
- **Normalization Policy**: Consecutive whitespace is collapsed to a single space and leading/trailing whitespace is stripped. Case is preserved so casing errors are not hidden.

## Limitations
- OCR accuracy alone does **not** establish document authenticity or biometric identity verification.
