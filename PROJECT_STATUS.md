# Project Status

**Current State:** `WORK IN PROGRESS — DEVELOPMENT PAUSED`

JobRadar AI is paused in a clean, runnable local development state. Core backend and frontend engineering stages (Stages 1 through 4.7) are complete and verified, while multi-source Indian job discovery (Stage 4.8.2+) remains unfinished.

---

## Completed Milestones

- **Stage 1 — Foundation**: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 + React/TypeScript/Vite dashboard shell.
- **Stage 2 — Career Profiles & Readiness**: Multi-profile CRUD, active profile switching, PDF resume text extraction (`pypdf`), skill management, and deterministic profile readiness evaluation.
- **Stage 3.1–3.8 — Job Management & Ingestion**:
  - Shared `Job` pool CRUD, search/filtering/sorting, and dashboard stats.
  - Deterministic normalization (`normalization_service.py`) and 3-tier deduplication (`deduplication_service.py`).
  - Pluggable `JobSourceAdapter` / `SourceRegistry`, `GreenhouseAdapter`, `APScheduler` interval scheduler, and `IngestionRun` history APIs.
- **Stage 4.1–4.3 — Requirement Intelligence**:
  - Deterministic job requirement extraction (`job_extraction_service.py`).
  - Canonical `Skill` / `SkillAlias` taxonomy and normalization (`skill_taxonomy.py`, `skill_normalization_service.py`).
  - Optional OpenAI-compatible AI job analysis with prompt-injection fencing and versioned caching (`job_ai_analysis_service.py`).
- **Stage 4.4–4.6 — Matching, Scoring, Priority & UI**:
  - Deterministic profile-to-job matching across 8 dimensions (`profile_job_matching_service.py`).
  - Weighted compatibility scoring (`0–100` or `None`), `skill_resolution_rate`, `evidence_completeness`, `confidence_tier`, and conservative `eligibility_assessment` (`match_scoring_service.py`).
  - Freshness, lifecycle gates, `priority_score`, and profile-scoped `priority_rank` (`priority_scoring_service.py`).
  - `RecommendedJobsPage`, `MatchDetailsPanel`, `MatchBadges`, and `AllJobsPage` / `JobDetailsPanel` integration.
- **Stage 4.7 — Application Tracking & Lifecycle Sync**:
  - Profile-scoped `Application` CRUD API (`/api/v1/profiles/{profile_id}/applications`) with atomic `JobMatch` priority synchronization (`application_service.py`).
  - Live `ApplicationsPage` and shared `JobTrackingControls` across **Recommended Jobs**, **Match Details**, and **All Jobs**.
- **Stage 4.8.1 & 4.8.2A (Audits Only)**: Architecture audit of the discovery pipeline and feasibility assessment of Indian job sources.

---

## Unfinished Work

- **Multi-Source Job Discovery (Stage 4.8.2B+)**:
  - Additional public ATS adapters (`LeverAdapter`, `AshbyAdapter`).
  - Permitted Indian aggregator integration (e.g., `Adzuna India` `/in/`) and profile-driven on-demand discovery.
  - Automatic post-ingestion Stage 4.1 extraction and removed-job expiration detection.
  - Source Management & Ingestion History UI (currently `SettingsPage.tsx` is a static placeholder).
- **Frontend Automated Test Suite**: Only `tsc -b && vite build` is configured; no Vitest/Playwright test suite exists yet.
- **Unresolved Domain Modeling**:
  - Mandatory vs. optional certification/experience flags in Stage 4.1 extraction.
  - Structured work-authorization / visa sponsorship fields on `UserProfile` and `JobRequirementsData`.

---

## Known Technical Debt

1. **In-Process Scheduler & Locks**: `IngestionSchedulerService` and `executor.py` locks are process-local (`--workers 1` required).
2. **Application Hydration Cap**: `RecommendedJobsPage` and `AllJobsPage` fetch `listApplications(..., { limit: 100 })` into memory; profiles with $>100$ tracked applications would miss older entries in inline status lookups.
3. **Unused Legacy Mock File**: `frontend/src/data/mockData.ts` (and `JobItem`/`ApplicationItem` in `types/index.ts`) is no longer imported by any page.
4. **Wall-Clock Freshness Drift**: `priority_score` uses `Job.posted_at` age at evaluation time; no background job refreshes priorities as days pass without re-evaluation.
5. **Minor Test Coverage Gaps in `test_applications.py`**: `refresh_profile_priority_ranks` rollback isolation, outdated `matching_version` preservation, notes-only `PATCH`, and explicit `applied_at` clear/replace were verified by code inspection rather than dedicated test cases.

---

## Recommended Next Steps When Resuming Development

1. Implement `LeverAdapter` and `AshbyAdapter` alongside post-ingestion auto-extraction and closed-job expiration detection (Stage 4.8.2B).
2. Implement `AdzunaAdapter` (`in`) and profile-driven on-demand discovery (Stage 4.8.3).
3. Replace `SettingsPage.tsx` placeholder with a Source Management & Ingestion History UI (Stage 4.8.4).
4. Paginate or filter `listApplications` by visible `job_id`s if tracked applications exceed `100` per profile.
