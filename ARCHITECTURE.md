# Architecture

This document describes the existing JobRadar AI architecture as implemented.

---

## System Overview

JobRadar AI is a local, single-user web application with a React + TypeScript frontend and a FastAPI + PostgreSQL backend. One shared job pool is evaluated independently against multiple career profiles.

---

## Backend Architecture (`backend/app/`)

### Core & Persistence (`app/core/`, `app/models/`)
- **Database**: PostgreSQL 16 via SQLAlchemy 2.0 (`database.py`) and Alembic migrations (`backend/alembic/versions/`).
- **Key Models**:
  - `UserProfile`, `UserSkill`, `Skill`, `SkillAlias` (`models/user.py`): Independent career profiles, canonical skill catalog, and alias mappings.
  - `Job`, `JobSkill`, `JobSource`, `IngestionRun` (`models/job.py`): Shared normalized job pool, source configurations, and ingestion execution logs.
  - `JobMatch`, `Application` (`models/match.py`): Profile-scoped `(profile_id, job_id)` match evidence/scores/ranks and application lifecycle records.

### API Layer (`app/api/v1/`)
- `profiles.py`: Profile CRUD, activation, resume upload, profile skills, readiness, and match endpoints (`/matches`, `/jobs/{job_id}/match`, `/matches/evaluate-batch`).
- `jobs.py`: Job CRUD, search/filtering/pagination, stats (`/jobs/stats`), requirement extraction, and AI analysis triggers.
- `applications.py`: Profile-scoped application CRUD (`/profiles/{profile_id}/applications`).
- `sources.py` & `ingestion_runs.py`: `JobSource` management, schedule configuration, manual ingestion triggers, and `IngestionRun` history.
- `skills.py`: Canonical skill catalog and normalization utilities.

### Service Layer (`app/services/`)
1. **Ingestion Pipeline (`services/ingestion/`)**:
   - `JobSourceAdapter` (`base.py`) + `SourceRegistry` (`registry.py`) with `GreenhouseAdapter` (`adapters/greenhouse.py`).
   - `run_source_ingestion` (`pipeline.py`) normalizes via `normalization_service.py` and deduplicates via `deduplication_service.py` (Strategy A: `(source_id, external_id)`, Strategy B: `normalized_url`, Strategy C: SHA-256 `(company, title, location)`).
   - `executor.py` and `scheduler.py` manage in-process per-source locks and `APScheduler` interval jobs.
2. **Requirement Extraction & Skill Normalization**:
   - `job_extraction_service.py` (Stage 4.1): Deterministic section-aware extraction of category, seniority, experience years, skill buckets, education, and certifications.
   - `skill_taxonomy.py` & `skill_normalization_service.py` (Stage 4.2): Resolves aliases deterministically without conflating distinct technologies (e.g., `Java` vs. `JavaScript`).
3. **Optional AI Analysis (`job_ai_analysis_service.py`, `services/ai/`)**:
   - OpenAI-compatible `AIProvider` (`openai_provider.py`) with `<untrusted_job_description>` fencing, Pydantic schema validation, versioned caching, and bounded retries.
4. **Matching, Scoring & Ranking**:
   - `profile_job_matching_service.py` (Stage 4.4): Evaluates 8 deterministic dimensions (`skill`, `role`, `experience`, `seniority`, `location`, `employment`, `education`, `certification`) and manages staleness invalidation (`mark_profile_matches_stale`, `mark_job_matches_stale`, `mark_profile_job_match_stale`).
   - `match_scoring_service.py` (Stage 4.5.2): Computes weighted `match_score` (`0–100` or `None` when active weight $< 20$), `skill_resolution_rate`, `evidence_completeness`, `confidence_tier`, and conservative `eligibility_assessment`.
   - `priority_scoring_service.py` (Stage 4.5.3): Computes `priority_score` from `match_score`, `Job.posted_at` freshness, `eligibility_assessment`, and `Application.status` lifecycle gates, and refreshes profile-scoped `priority_rank`.
5. **Application Lifecycle Sync (`application_service.py`)**:
   - Performs atomic `Application` mutations and synchronizes `JobMatch.priority_score`, `ranking_factors`, and `priority_rank` within the same database transaction without re-running Stage 4.4 matching.

---

## Frontend Architecture (`frontend/src/`)

- **API Client (`api/client.ts`) & Types (`types/index.ts`)**: Typed `fetch` wrapper against `VITE_API_BASE_URL` (default `http://localhost:8000`).
- **Layout (`components/layout/`)**: `DashboardLayout`, `Sidebar`, and `Header` with backend `/health` indicator.
- **Pages (`pages/`)**:
  - `OverviewPage.tsx`: Job pool statistics from `/api/v1/jobs/stats`.
  - `RecommendedJobsPage.tsx`: Profile-scoped match list, batch/single evaluation controls, server-side sorting (`priority`, `match`, `evaluated_at`), current-page filters, pagination, and inline `JobTrackingControls`.
  - `AllJobsPage.tsx`: Shared job pool search/filter/CRUD, tracking profile selector, and `JobDetailsPanel`.
  - `ApplicationsPage.tsx`: Profile-scoped application pipeline with status filters, status/notes editing, and delete confirmation.
  - `ProfilePage.tsx`: Career profile CRUD, active switching, PDF resume upload, skills, and readiness.
  - `SettingsPage.tsx`: Static configuration placeholder.
- **Match & Tracking Components**: `MatchDetailsPanel.tsx`, `MatchBadges.tsx`, `JobTrackingControls.tsx`, `StatusBadge.tsx`.
