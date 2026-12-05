# JobRadar AI

> An experimental AI-powered personal job discovery and matching platform.

> **Status: WORK IN PROGRESS — DEVELOPMENT PAUSED**
>
> Development paused. Core engineering components have been implemented, but complete job discovery and production readiness remain unfinished.

---

## Overview

**JobRadar AI** is a single-user personal job discovery, requirement analysis, profile-to-job matching, and application tracking application built with FastAPI, PostgreSQL, and React + TypeScript.

### Original Problem Statement & Vision

Job seekers often juggle multiple career tracks (e.g., Backend Engineering vs. Cloud/Platform) across dozens of job portals without a transparent way to evaluate *why* a role fits, what requirements are missing, or which opportunities to prioritize.

The original goal of JobRadar AI is **resume-based job discovery and prioritization**:
1. Maintain multiple independent career profiles with resumes, skills, target roles, and preferences.
2. Automatically discover jobs from permitted sources (with an eventual focus on the Indian IT market).
3. Deterministically extract requirements, normalize skills, and optionally run structured AI job analysis.
4. Score compatibility, assess eligibility conservatively, rank application priority per profile, and track manual applications.

**Honest Scope Note:** Core matching, scoring, ranking, and application tracking engineering components are implemented and tested, **but complete job discovery across Indian job sources has not yet been achieved** (only the public Greenhouse Job Board adapter is implemented; most major Indian job portals do not offer permitted public search APIs). JobRadar AI is **not production-ready**.

---

## Current Feature Status

### Implemented & Verified
- **Multi-Profile Career Management**: Create, edit, activate/switch, and delete independent `UserProfile`s, upload PDF resumes (`pypdf` text extraction), manage profile skills with canonical taxonomy normalization, and compute profile readiness.
- **Shared Job Pool & Deduplication**: Job CRUD, search/filtering/sorting, dashboard stats, deterministic normalization (`normalization_service.py`), and 3-tier deduplication (`source_id + external_id`, `normalized_url`, and SHA-256 `(company, title, location)` fingerprint).
- **Greenhouse Ingestion & Scheduling**: Public `GreenhouseAdapter` (`boards-api.greenhouse.io`), `JobSource` / `IngestionRun` persistence, and single-process `APScheduler` 6-hour interval scheduling.
- **Deterministic Requirement Extraction (Stage 4.1) & Skill Taxonomy (Stage 4.2)**: Rule-based extraction of category, seniority, experience bounds, required/preferred/mentioned skills, education, certifications, and canonical `Skill` / `SkillAlias` normalization.
- **Optional AI Job Analysis (Stage 4.3)**: OpenAI-compatible `AIProvider` abstraction with prompt-injection fencing, structured Pydantic validation, versioned caching, and bounded retries (triggered explicitly per job; requires `AI_API_KEY`).
- **Deterministic Matching, Scoring, Eligibility & Priority Ranking (Stages 4.4–4.5)**: 9-dimension weighted compatibility scoring (`0–100` or `None`), independent `skill_resolution_rate`, `evidence_completeness`, `confidence_tier`, conservative `eligibility_assessment`, and profile-scoped `priority_score` / `priority_rank` with freshness and lifecycle gates.
- **Application Lifecycle Tracking (Stage 4.7)**: Profile-scoped `Application` CRUD (`saved`, `applied`, `interviewing`, `offer`, `rejected`, `withdrawn`, `archived`) with atomic priority synchronization and inline tracking in **Recommended Jobs**, **Match Details**, **All Jobs**, and **Applications**.

### Partially Implemented
- **Job Discovery**: Only `GreenhouseAdapter` is implemented; Lever, Ashby, and permitted Indian aggregator APIs (e.g., Adzuna India) are designed/audited but not implemented.
- **Source Management UI**: `SettingsPage` is a static configuration placeholder; sources and ingestion runs are currently managed via REST APIs (`/api/v1/sources`, `/api/v1/ingestion-runs`).
- **Automated Post-Ingestion Pipeline**: Newly ingested jobs are not automatically extracted or matched; extraction and batch matching are triggered via API/UI controls.

### Not Yet Implemented
- Additional ATS/aggregator adapters (Lever, Ashby, Adzuna India, etc.) and profile-driven on-demand external search.
- Automatic expiration/removal detection when a company closes a job on its board.
- Authentication / multi-user support (intentionally single-user local architecture).
- Production deployment, rate limiting, or distributed worker scheduling.

---

## Technology Stack

- **Backend**: Python 3.9+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, APScheduler, `httpx`, `pypdf`
- **Database**: PostgreSQL 16 (JSONB + relational models)
- **Frontend**: React 18, TypeScript, Vite, `lucide-react`
- **Testing**: `pytest` against isolated `jobradar_test` PostgreSQL database

---

## Architecture Overview

See [ARCHITECTURE.md](ARCHITECTURE.md) for the detailed system design and [PROJECT_STATUS.md](PROJECT_STATUS.md) for the full milestone and technical debt breakdown.

```text
React + TypeScript (Vite, :5173)
  │
  ▼ REST/JSON (/api/v1)
FastAPI Backend (:8000, single worker)
  ├── Profiles, Resumes, Skills & Readiness
  ├── Jobs, Normalization & 3-Tier Deduplication
  ├── Ingestion (APScheduler + SourceRegistry + GreenhouseAdapter)
  ├── Extraction (Stage 4.1) + Skill Taxonomy (Stage 4.2) + AI Analysis (Stage 4.3)
  ├── Matching, Scoring, Eligibility & Priority Ranking (Stages 4.4–4.5)
  └── Application Tracking & Atomic Priority Sync (Stage 4.7)
  │
  ▼ SQLAlchemy 2.0 + Alembic
PostgreSQL 16 (jobradar / jobradar_test)
```

---

## Repository Structure

```text
JobRadar AI/
├── .env.example                 # Environment variable template
├── .gitignore
├── ARCHITECTURE.md              # Detailed architecture reference
├── PROJECT_STATUS.md            # Development status & technical debt
├── README.md
├── docker-compose.yml           # Local PostgreSQL 16 container
├── backend/
│   ├── alembic/                 # Database migrations
│   ├── alembic.ini
│   ├── pyproject.toml           # Python dependencies & pytest config
│   ├── app/
│   │   ├── api/v1/              # FastAPI routers (profiles, jobs, applications, sources, skills)
│   │   ├── core/                # Config & SQLAlchemy session setup
│   │   ├── models/              # ORM models (UserProfile, Job, JobMatch, Application, etc.)
│   │   ├── schemas/             # Pydantic request/response schemas
│   │   └── services/            # Business logic, ingestion, extraction, AI, matching, scoring
│   └── tests/                   # Backend pytest suite (140 tests)
└── frontend/
    ├── package.json
    ├── vite.config.ts
    └── src/
        ├── api/client.ts        # Typed fetch API client
        ├── components/          # Layout, badges, jobs, profile, match & tracking components
        ├── pages/               # Overview, RecommendedJobs, AllJobs, Applications, Profile, Settings
        └── types/index.ts       # TypeScript contracts
```

---

## Local Setup & Running

### Prerequisites
- Docker & Docker Compose (or local PostgreSQL 16)
- Python 3.9+ (tested on Python 3.9.6)
- Node.js 18+ & npm

### 1. Environment Variables

```bash
cp .env.example .env
```

Edit `.env` if you want to enable optional Stage 4.3 AI analysis (`AI_API_KEY=...`). Leave `AI_API_KEY` empty to use all deterministic features without an LLM.

### 2. Start PostgreSQL

```bash
docker compose up -d
```

### 3. Database Setup & Backend Startup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:app --reload --port 8000 --workers 1
```

> **Note:** Run with `--workers 1` because APScheduler and per-source ingestion locks run in-process.

Verify health: `curl http://localhost:8000/health`

### 4. Frontend Startup

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser. (Use `http://localhost:5173`, not `http://127.0.0.1:5173`, to match the default `CORS_ORIGINS` setting.)

---

## Testing

Backend tests run against an isolated `jobradar_test` database configured in `backend/tests/conftest.py`. Ensure `jobradar_test` exists in PostgreSQL before running `pytest`:

```bash
docker exec -it jobradar_postgres psql -U jobradar -d postgres -c "CREATE DATABASE jobradar_test;"
```

Run backend tests:
```bash
cd backend
source .venv/bin/activate
pytest -v
```

Run frontend TypeScript check & production build:
```bash
cd frontend
npm run build
```

---

## Known Limitations

- **Limited Job Source Coverage**: Only `GreenhouseAdapter` is implemented; Indian job portals (Naukri, Indeed India, Foundit, Wellfound, etc.) do not provide permitted public search APIs and must be added manually via **All Jobs $\to$ + Add Job**.
- **In-Process Scheduler**: `APScheduler` and ingestion locks are process-local (`--workers 1` required).
- **No Auto-Extraction on Ingestion**: Ingested jobs require triggering extraction before full skill/experience matching.
- **Conservative Eligibility Limits**: `likely_ineligible` is not triggered automatically because Stage 4.1 does not distinguish mandatory vs. optional requirements and work-authorization fields are not modeled.
- **Frontend Application Hydration Cap**: `RecommendedJobsPage` and `AllJobsPage` hydrate up to `100` tracked applications per profile (`limit: 100`).
- **Single-User Local App**: No authentication, authorization, or multi-tenant isolation.

---

## Future Roadmap (When Development Resumes)

1. Implement Lever, Ashby, and permitted Indian aggregator (`Adzuna India`) adapters (Stage 4.8.2B–4.8.3).
2. Auto-trigger deterministic Stage 4.1 extraction on newly ingested jobs and detect expired/removed ATS listings.
3. Build Source Management & Ingestion History UI on `SettingsPage` (Stage 4.8.4).
4. Add structured work-authorization fields and mandatory-vs-preferred certification tagging.
5. Add frontend automated tests (Vitest / Playwright) and CI checks.
