# TrustBench Deployment Guide

## Required Environment Variables (Production)
- `APP_ENV=production`
- `AUTH_SECRET_KEY=<32+ character random secret>` (startup fails if missing or `< 32` chars in production)
- `COOKIE_SECURE=true`
- `CORS_ORIGINS=https://your-frontend-domain.example`
- `DATABASE_PATH=/data/trustbench_experiments.db`

## Local Development Ports
- **Frontend**: `http://localhost:5173` (`VITE_API_BASE_URL=http://127.0.0.1:8001` in `trustbench-dashboard/.env.local`)
- **TrustBench Backend**: `http://127.0.0.1:8001` (port `8000` is reserved for other local services)
