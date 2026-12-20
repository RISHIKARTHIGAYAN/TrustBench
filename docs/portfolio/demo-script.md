# TrustBench 5–7 Minute Portfolio Demo Script

1. **Problem (0:30)**: OCR models degrade sharply under real-world capture conditions (blur, low light, JPEG compression). TrustBench measures this systematically.
2. **Sign In & Session Persistence (1:00)**: Sign in as `admin@trustbench.com` at `http://localhost:5173`. Show the `ADMIN` role badge and press `F5` to demonstrate persistent HttpOnly refresh-token rotation.
3. **Overview & Datasets (1:30)**: Review aggregate CER/WER/Field Accuracy KPIs and inspect versioned synthetic KYC datasets.
4. **Run Benchmark (2:30)**: Configure RapidOCR across all 7 degradation scenarios (`seed=42`, `n=2`) and execute.
5. **Scenario & Field Analysis (4:00)**: Show the **Scenario Reliability Heatmap** and **Field Failure Breakdown** stacked bars.
6. **Experiment History, Details & Exports (5:00)**: Show the chronological **OCR Performance Trend**, open **Experiment Details**, and download a **PDF** report, **CSV**, and **JSON** export.
7. **RBAC & API Keys (6:00)**: Show **Workspaces & API** (scoped `tb_live_...` keys, member roles) and explain `admin` vs `evaluator` vs `viewer` boundaries and synthetic-data limitations.
