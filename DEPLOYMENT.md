# TOMATO LIVE — Load Testing & Deployment Guide (`DEPLOYMENT.md`)

## Local Development (Windows + Native PostgreSQL 18.3)
1. Start Redis 7 via Docker (do **not** create a PostgreSQL container):
   ```powershell
   docker compose up -d redis
   ```
2. Apply migrations & seed demo data:
   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   alembic upgrade head
   python ..\scripts\seed_demo.py
   ```
3. Run FastAPI, Celery Worker (`--pool=solo` on Windows), and Celery Beat in separate terminals:
   ```powershell
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
   celery -A app.workers.celery_app:celery_app beat --loglevel=info
   ```
4. Run Frontend:
   ```powershell
   cd frontend
   npm run dev
   ```

## Load Simulator Profiles (`simulator/run_simulation.py`)
```powershell
python simulator/run_simulation.py --profile smoke --base-url http://localhost:8000
python simulator/run_simulation.py --profile small --base-url http://localhost:8000
python simulator/run_simulation.py --profile medium --base-url http://localhost:8000
python simulator/run_simulation.py --profile large --base-url http://localhost:8000
python simulator/run_simulation.py --profile gps_stress --base-url http://localhost:8000 --duration-s 15
python simulator/run_simulation.py --profile burst --base-url http://localhost:8000
```
Each run saves both JSON and Markdown reports to `simulator/reports/`.

## Production Reverse Proxy
Use [deploy/nginx.conf](file:///d:/tomato_user/deploy/nginx.conf) with TLS termination, WebSocket upgrade headers, SSE buffering disabled, and `/metrics` restricted to internal networks.
Set `DOCKER_DATABASE_URL` when running containerized backend replicas against host PostgreSQL (`host.docker.internal:5432`).
