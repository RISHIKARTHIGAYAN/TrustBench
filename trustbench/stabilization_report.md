# TrustBench Stabilization Report

## Local Repository Status
The local TrustBench repository at C:\Users\OMEN\Downloads\M.Tech files\Github Repos\TrustBench has a different structure than the GitHub reference repository.

## Known Issues from Previous Implementation Session

### Files Reported as Modified:
1. **trustbench/db.py** - SQLModel ORM models and database helpers
   - Issue: Indentation errors, potential duplicate definitions
   - Status: Local file not found at expected path

2. **trustbench/api/routes.py** - FastAPI read-only API routes
   - Issue: Potential syntax errors, incomplete methods
   - Status: Local file structure differs from GitHub

3. **benchmark_service.py** - Benchmark service logic
   - Issue: Placeholder logic comparing ground truth against itself
   - Status: File location unknown in local repo

4. **benchmark_runner.py** - Benchmark execution runner
   - Issue: Ground-truth-as-prediction placeholder logic
   - status: Likely replaced with run_benchmark.py variant

5. **test_db_persistence.py** - Database persistence tests
   - Issue: Unknown specific errors
   - Status: Not found in standard test locations

### Error Types Reported:
- Indentation errors
- Duplicate definitions
- Malformed SQL statements
- Incomplete methods
- Placeholder OCR logic (ground truth compared against itself)

### Temporary Files to Identify:
- test_import.py
- db_inspect.py
- run_tests.bat

## Restoration Plan (PHASE B)

### 1. Repair Python Syntax and Imports
- Fix all indentation to use consistent 4-space indent
- Remove duplicate function/class definitions
- Fix broken imports (ensure all referenced modules exist)
- Validate Python compilation of all backend modules

### 2. Database Initialization and Migrations
- Repair create_db_engine() function
- Fix create_all_tables() additive migration logic
- Restore run_migrations() Alembic integration
- Preserve existing database records (no drop-and-recreate)

### 3. Restore Experiment Persistence
- Fix save_experiment() function
- Restore experiment_results persistence
- Ensure TRSScore and MTTSScore proper saving
- Verify database schema supports all required fields

### 4. Restore OCR Benchmark Pipeline
- Remove ground-truth-as-prediction placeholder logic
- Restore actual OCR inference (RapidOCR/Tesseract)
- Ensure real benchmark comparison, not self-comparison
- Preserve existing metrics: CER, WER, exact/normalized field accuracy

### 5. Preserve Existing Functionality
- Normalization routines
- Evaluation metrics computation
- Confidence intervals calculation
- Cluster bootstrap resampling
- Multi-turn evaluator functionality

## Verification Plan (PHASE C)

### Required Checks:
1. Python compilation of every backend application module
2. Database initialization against fresh temporary database
3. Database initialization against copy of existing database
4. Existing backend test suite execution
5. Synthetic benchmark with RapidOCR
6. Synthetic benchmark with Tesseract (where available)
7. Frontend build (if backend stabilization successful)

### Important Constraints:
- Do not claim tests passed unless they actually ran and passed
- Do not create fake OCR metrics
- Do not implement additional dataset functionality yet
- Do not replace existing architecture wholesale
- Do not delete or overwrite the original SQLite database
- Do not commit, push or deploy
- Do not use Playwright
- Do not begin frontend dataset management
- Stop after stabilization and verification

## Next Steps
Given the local repository structure differs from GitHub reference, the immediate next step is to:
1. Map the actual local file structure
2. Identify which files exist and their current state
3. Compare against GitHub originals to identify specific deviations
4. Begin syntax and import repairs on workable files
