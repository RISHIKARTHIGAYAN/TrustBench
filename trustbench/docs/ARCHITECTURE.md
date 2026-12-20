# TrustBench Architecture

TrustBench is a modular KYC OCR resilience evaluation platform:

```mermaid
flowchart LR
  UI["React + TypeScript Frontend (trustbench-dashboard)"] -->|HTTP/JSON| API["FastAPI API (app/api/routes.py)"]
  API --> Service["Benchmark & Analysis Services"]
  Service --> Quality["Quality Engine (quality_engine.py)"]
  Service --> Scenario["Scenario Engine (scenario_engine.py)"]
  Service --> Runner["Benchmark Runner (benchmark_runner.py)"]
  Runner --> OCR["RapidOCR Adapter (rapidocr_adapter.py)"]
  OCR --> Extractor["Shared Field Extractor (field_extractor.py)"]
  Runner --> Metrics["Metrics Engine (metrics.py & field_extractor.py)"]
  Service --> DB["SQLite Persistence (core/db.py)"]
```
