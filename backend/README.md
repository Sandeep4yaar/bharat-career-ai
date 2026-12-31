# BHARAT CAREER AI — Phase 2 Backend (FastAPI + PostgreSQL)

Production-ready REST API, PostgreSQL schema, versioned Corrigendum engine, and strict sector-isolated Smart Alert service for **Bharat Career AI**.

## Core Capabilities
1. **Official-Source Verification**: Every vacancy enforces HTTPS `notification_url`, `apply_url`, verified `official_portal_domain`, `notification_ref`, and `source_sha256` checksum auditing.
2. **Versioned Corrigendum Tracking**: Atomic `v1.1`, `v1.2`, ... amendments with structured `previous_value` -> `revised_value` diffs, automatic parent vacancy updates (`closing_date`, `vacancies_count`), and impacted alert-rule detection.
3. **Strict Sector-Isolated Smart Alerts**: A subscriber selecting `Karnataka` + `["Government"]` strictly receives zero `Private` notifications.
4. **Employment News Factual Digests**: Authorized-style factual summaries referencing official notices without copying copyrighted full publications.
5. **Free Public Access**: All discovery, search, corrigendum, recommendation, and analytics endpoints work with zero authentication. Only ingestion endpoints (`POST /api/v1/vacancies`, `POST /api/v1/vacancies/{id}/corrigenda`) require `X-API-Key`.

## Quick Start (Local Zero-Setup Mode with SQLite)
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
Open interactive Swagger docs at `http://localhost:8000/docs`.

## Production Deployment (PostgreSQL + Docker Compose)
```bash
cp .env.example .env
docker compose up --build
```
The PostgreSQL container automatically applies `db/schema.sql` on first boot.

## Running Automated Tests
```bash
python3 -m unittest discover -s tests -v
```
