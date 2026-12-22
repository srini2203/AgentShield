# Local Development Guide

## Quickstart (Zero-Infrastructure SQLite Mode)
1. Activate `.venv` and install dependencies:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. Configure `.env` from `.env.example` (set `GEMINI_API_KEY` for live inference).
3. Start the FastAPI backend (runs embedded gateway + SQLite platform DB automatically):
   ```powershell
   python run.py
   ```
4. Start the standalone LLM Gateway (optional if using embedded mode):
   ```powershell
   uvicorn gateway.app:app --host 127.0.0.1 --port 8001
   ```
5. Start the Streamlit dashboard:
   ```powershell
   streamlit run dashboard/streamlit_app.py
   ```

## Full Docker Compose Stack (PostgreSQL + pgvector + Prometheus + Grafana)
```powershell
docker compose up --build
```
To include optional local Ollama:
```powershell
docker compose --profile ollama up --build
```

## Database Migrations (Alembic)
```powershell
alembic upgrade head
```
