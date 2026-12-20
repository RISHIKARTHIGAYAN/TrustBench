@echo off
cd C:\Users\OMEN\Downloads\M.Tech files\Github Repos\TrustBench\trustbench\backend
python -m pytest tests/test_db_persistence.py -v --tb=short 2>&1
pause