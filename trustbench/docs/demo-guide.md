# Reproducible Demo Guide

1. **Start Backend & Frontend** (see `setup-and-installation.md`).
2. **Quick Test**: In **Run Benchmark**, select `rapidocr`, `sample_count = 1`, `seed = 42`, and all 7 scenarios. Click **Run Benchmark**.
3. **Full 70-Case Benchmark**: Set `sample_count = 10`, `seed = 42`, all 7 scenarios (70 cases).
4. **Inspect Failures & Export**: In **Experiment Details**, filter by scenario/status, click **Inspect** to view raw OCR output vs. ground-truth fields, or click **Export CSV** / **Export JSON**.
5. **Compare Experiments**: In **Experiment History**, select any two persisted experiments to view aggregate and per-scenario deltas.
