# Setup & Installation

## Backend (`trustbench/backend`)
1. Create/activate Python 3.12+ virtual environment (`.venv`).
2. Install dependencies: `pip install -e .` (or `requirements.txt`).
3. Start FastAPI:
   ```powershell
   cd trustbench\backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
   ```

## Frontend (`trustbench-dashboard`)
1. Install dependencies: `npm install`
2. Configure `.env` with `VITE_API_BASE_URL=http://127.0.0.1:8000`
3. Start Vite dev server:
   ```powershell
   cd trustbench-dashboard
   npm run dev
   ```
