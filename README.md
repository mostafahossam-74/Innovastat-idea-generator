# Innovastat Research Idea Network

A SaaS platform for individual doctors, in the same family as InnovaEvidence and InnovaHospital.
Doctors join a network organised by specialty. Each month an AI agent reads the new literature in
each specialty, identifies research gaps, suggests studies (original articles and meta-analyses),
and prepares full proposals for the ideas doctors accept. **Every AI output is reviewed by an
Innovastat researcher and then approved by an administrator before it moves on.**

## Workflow

```
 Monthly (1st of the month, for the previous month), per active specialty
 ┌──────────────────────────────────────────────────────────────────────────┐
 │ 1. Literature scan  PubMed + ClinicalTrials.gov → AI writes the monthly   │
 │                     update                       → researcher → admin     │
 │ 2. Gap analysis     AI identifies 4-8 research gaps → researcher → admin  │
 │                     (per gap)                                             │
 │ 3. Idea generation  AI proposes 1-3 studies per approved gap              │
 │                     → researcher → admin → sent to every doctor in the    │
 │                     specialty                                             │
 │ 4. Proposal         Doctor clicks "I'm interested" → duplicate check      │
 │                     (PubMed SR/MA, ClinicalTrials.gov, PROSPERO) → AI     │
 │                     writes the full proposal → researcher → admin →       │
 │                     delivered to the doctor                               │
 └──────────────────────────────────────────────────────────────────────────┘
```

Review rules (enforced by the API, see `backend/app/pipeline.py`):

| Item status          | Who acts   | Decisions                                                        |
|----------------------|------------|------------------------------------------------------------------|
| `pending_researcher` | Researcher | approve → `pending_admin`, reject (comment required), edit       |
| `pending_admin`      | Admin      | approve → `approved` (starts the next step), reject, return to researcher, edit |
| `failed` / `rejected`| Team       | regenerate; the reviewers' comments go to the AI as feedback     |

Every decision is kept in an audit trail. Doctors never see an item before the admin approves it.

## Roles

- **Admin:** manages specialties, their search queries, and the people in the network; starts scans; gives the final approval at every step.
- **Researcher:** reviews and corrects each AI draft first.
- **Doctor:** receives approved ideas, accepts or declines them, and receives the approved proposals.

## Screenshots

| | |
|---|---|
| ![Admin dashboard](docs/screenshots/1-admin-dashboard.png) | ![Researcher reviewing the literature update](docs/screenshots/2-researcher-review-digest.png) |
| ![Run pipeline: gaps and ideas](docs/screenshots/3-run-pipeline.png) | ![Doctor inbox](docs/screenshots/4-doctor-inbox.png) |
| ![Admin approving a proposal](docs/screenshots/5-admin-proposal-review.png) | ![Proposal delivered to the doctor](docs/screenshots/6-doctor-proposal-delivered.png) |

(Screenshots use the offline demo mode, so the content is placeholder text.)

## Architecture

- **Backend:** Python, FastAPI, SQLAlchemy (SQLite by default, Postgres via `DATABASE_URL`), and APScheduler for the monthly run.
- **AI agent:** Claude (`claude-opus-5-5`) through the official `anthropic` SDK. Each step is a single structured-output call (Pydantic schemas in `backend/app/ai/schemas.py`), so the output is always valid, typed JSON. Prompts tell the model to cite only the retrieved records, by PMID, NCT or CRD number. Server-side refusal fallback is enabled.
- **Literature:** `backend/app/literature/`
  - PubMed via NCBI E-utilities: records added during the month, plus a search for existing systematic reviews and meta-analyses when checking for duplicates.
  - ClinicalTrials.gov API v2: trials registered or updated during the month.
  - PROSPERO: **off by default.** PROSPERO has no documented public API. The client is pluggable (`PROSPERO_ENABLED`, `PROSPERO_SEARCH_URL`); confirm access with CRD before enabling it. Without it, the duplicate check still covers published reviews through PubMed.
  - Each source fails independently, and any failures are shown on the run.
- **Frontend:** React, TypeScript and Vite (`frontend/`).

## Running locally

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && python -m app.seed && uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend && npm install && npm run dev   # http://localhost:5173
```

By default the app runs fully **offline**: `AI_MODE=mock` and `LITERATURE_MODE=mock` use sample
data, so you can click through the whole workflow. To use the real agent and real sources, create
`backend/.env`:

```env
AI_MODE=claude
LITERATURE_MODE=live
ANTHROPIC_API_KEY=...            # or run `ant auth login` once on this machine
NCBI_API_KEY=...                 # optional; raises PubMed's rate limit from 3 to 10 requests/s
NCBI_EMAIL=research@yourco.com   # NCBI asks API users to identify themselves
```

Other settings (see `backend/app/config.py`): `AI_MODEL`, `AI_EFFORT` (default `high`),
`PUBMED_MAX_RESULTS`, `CTGOV_MAX_RESULTS`, `SCHEDULER_ENABLED`, `SCAN_DAY_OF_MONTH`,
`SCAN_HOUR_UTC`, `DATABASE_URL`, `CORS_ORIGINS`.

### Tests

```bash
cd backend && python -m pytest
```

The tests cover the full four-step workflow, role permissions, edits and regeneration, the doctor
accept/decline flow, the PubMed and ClinicalTrials.gov parsers, and the exact request sent to
Claude (using a fake HTTP transport, so no API calls).

## Before production

This is an MVP. Before real doctors use it:

1. **Authentication.** The demo sign-in sends a user id in a header. Replace it with real authentication (OIDC/SSO or email magic links) and sessions.
2. **Job queue.** AI steps run as FastAPI background tasks inside the web process. Move them to a worker (Celery, RQ or Arq) so long runs survive restarts and can be retried.
3. **Database.** Use Postgres with migrations (Alembic).
4. **Notifications.** Email doctors when ideas or proposals arrive, and email reviewers when their queue changes.
5. **Cost controls.** Cap records per run, and consider the Message Batches API (50% cheaper) for the monthly scans, since they are not urgent.
6. **SaaS layer.** Add subscriptions and billing for individual doctors, tiers by specialty count or proposals per month, and organisation accounts.
