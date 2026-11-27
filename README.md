# Intelligent Incremental Data Pipeline with Automated Recovery and Self-Healing

An enterprise-grade full-stack data engineering platform built with **React.js**, **Bootstrap 5**, **Chart.js**, **Python FastAPI**, **Pandas**, **NumPy**, **SQLAlchemy**, and **PostgreSQL**.

## Architecture

- **Frontend (`frontend/`)**: Responsive dark-navy enterprise dashboard with sidebar navigation, CSV upload & preview, failure simulation controls, recovery monitoring, interactive Chart.js analytics, and execution logs.
- **Backend (`backend/`)**: FastAPI REST API + modular incremental ETL & self-healing engine:
  - **Incremental Extractor (`extractor.py`)**: Extracts only records with `updated_at > last_watermark` (or `record_id > last_record_id` tie-breaker).
  - **Transformer & Validator (`transformer.py`)**: Uses Pandas & NumPy for trimming, email/phone/country normalization, type casting, null handling, business-rule validation, quarantine splitting, and deduplication.
  - **PostgreSQL UPSERT Loader (`loader.py`)**: Batch idempotent `INSERT ... ON CONFLICT (customer_id) DO UPDATE` into PostgreSQL.
  - **Checkpoint Manager (`checkpoint.py`)**: Persists watermarks, batch offsets, and processed counts in PostgreSQL for crash-safe resumption.
  - **Automated Failure Detector (`failure_detector.py`)**: Classifies transient DB outages, mid-stream interruptions, and data-quality anomalies.
  - **Self-Healing Engine (`recovery_engine.py`)**: Executes automatic retries with exponential backoff + jitter, quarantines malformed records, and resumes from the last committed checkpoint.
- **Sample Data (`data/samples/`)**: Three realistic customer datasets demonstrating initial load, incremental updates/duplicates, and dirty records for validation & recovery testing.

## Quick Start

### 1. Database (PostgreSQL)

Ensure PostgreSQL 14+ is running and create the database `capstone_pipeline` (or use `docker compose up -d` with the included `docker-compose.yml`).

Configure `backend/.env` from `.env.example`:

```env
DATABASE_URL=postgresql+psycopg2://postgres:postgres@localhost:5432/capstone_pipeline
```

### 2. Backend

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run backend unit tests:

```bash
cd backend
pytest -v
```

### 3. Frontend

```bash
cd frontend
npm install
npm start
```

Open `http://localhost:3000` in your browser.
