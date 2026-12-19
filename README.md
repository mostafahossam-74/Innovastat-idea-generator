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

## Roles and accounts

- **Admin:** manages specialties, their search queries, and the people in the network; approves doctor sign-ups; starts scans; gives the final approval at every step; retries failed background jobs.
- **Researcher:** reviews and corrects each AI draft first.
- **Doctor:** receives approved ideas, accepts or declines them, and receives the approved proposals.

People sign in with email and password. Admins **invite** people, and the invitee gets an emailed link to set their password. Doctors can also **sign up** themselves, but can't sign in until an admin approves them. "Forgot password" emails a reset link. Passwords are hashed with scrypt, and sessions last 14 days. Only hashes of session and invite tokens are stored, and a password reset signs the user out everywhere.

## Notifications

Everyone has an in-app notification list. Emails go out for the events that need action:

| Who | When |
|---|---|
| Researchers | A new literature update, gaps, ideas or a proposal is ready to review; the admin returned an item |
| Admins | An item is waiting for final approval; a doctor signed up or accepted an idea; an AI step failed for good *(in-app only)* |
| Doctors | A new idea was approved for them; their proposal is ready; their account was approved |

People can turn off emails in their profile. Without SMTP settings, emails are written to the server log instead of being sent.

## Screenshots

| | |
|---|---|
| ![Admin dashboard](docs/screenshots/1-admin-dashboard.png) | ![Researcher reviewing the literature update](docs/screenshots/2-researcher-review-digest.png) |
| ![Run pipeline: gaps and ideas](docs/screenshots/3-run-pipeline.png) | ![Doctor inbox](docs/screenshots/4-doctor-inbox.png) |
| ![Admin approving a proposal](docs/screenshots/5-admin-proposal-review.png) | ![Proposal delivered to the doctor](docs/screenshots/6-doctor-proposal-delivered.png) |
| ![Sign in](docs/screenshots/7-sign-in.png) | ![Approving doctor sign-ups](docs/screenshots/8-people-approvals.png) |
| ![Invite link: set password](docs/screenshots/9-set-password.png) | ![Doctor notifications](docs/screenshots/10-notifications.png) |

(Screenshots use the offline demo mode, so the content is placeholder text.)

## Architecture

- **Backend:** Python, FastAPI, SQLAlchemy (SQLite by default, Postgres via `DATABASE_URL`), Alembic migrations (applied automatically at start-up), and APScheduler for the monthly run.
- **Background jobs** (`backend/app/jobs.py`): every AI step and email is a job stored in the database. A worker thread inside the API process runs them, or run `python -m app.worker` separately with `WORKER_ENABLED=false` on the API. Jobs are queued in the same transaction as the change that caused them. Failures are retried up to 3 times with backoff (30 s, then 60 s), and jobs interrupted by a restart are picked up again. Jobs that still fail appear on the admin dashboard with a Retry button.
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

`python -m app.seed` creates demo specialties and accounts. They all share the password `innovastat-demo` (change it with `SEED_DEMO_PASSWORD`):
`admin@innovastat.example`, `sara@innovastat.example` (researcher), `omar@example.org` and `lina@example.org` (cardiology), `youssef@example.org` (endocrinology), `mona@example.org` (oncology).

For a real deployment, skip the demo seed and create the first admin, then use the set-password link it prints:

```bash
cd backend && python -m app.seed --admin you@yourcompany.com "Your Name"
```

> If you ran the earlier version, delete `backend/innovastat.db` once. It was created before migrations existed.

By default the app runs fully **offline**: `AI_MODE=mock` and `LITERATURE_MODE=mock` use sample
data, so you can click through the whole workflow. To use the real agent, real sources and email,
create `backend/.env`:

```env
AI_MODE=claude
LITERATURE_MODE=live
ANTHROPIC_API_KEY=...            # or run `ant auth login` once on this machine
NCBI_API_KEY=...                 # optional; raises PubMed's rate limit from 3 to 10 requests/s
NCBI_EMAIL=research@yourco.com   # NCBI asks API users to identify themselves

APP_BASE_URL=https://ideas.yourco.com   # used in links inside emails
SMTP_HOST=smtp.yourprovider.com
SMTP_PORT=587
SMTP_USERNAME=...
SMTP_PASSWORD=...
MAIL_FROM=Innovastat <research@yourco.com>
```

Other settings (see `backend/app/config.py`): `AI_MODEL`, `AI_EFFORT` (default `high`),
`PUBMED_MAX_RESULTS`, `CTGOV_MAX_RESULTS`, `SCHEDULER_ENABLED`, `SCAN_DAY_OF_MONTH`,
`SCAN_HOUR_UTC`, `WORKER_ENABLED`, `SESSION_DAYS`, `INVITE_DAYS`, `ALLOW_DOCTOR_SIGNUP`,
`DATABASE_URL`, `CORS_ORIGINS`.

After changing a model, create a migration with `cd backend && alembic revision --autogenerate -m "..."`.

### Tests

```bash
cd backend && python -m pytest
```

The 21 tests cover the full four-step workflow, role permissions, edits and regeneration, the doctor
accept/decline flow, sign-in, invites, sign-up approval, password reset, job retries and crash
recovery, notifications and emails, the PubMed and ClinicalTrials.gov parsers, and the exact
request sent to Claude (using a fake HTTP transport, so no API calls).

## Before production

Done: real sign-in, durable background jobs with retries, notifications and email, and database migrations. Still to do:

1. **Verify live mode.** Run one month for one specialty with `AI_MODE=claude` and `LITERATURE_MODE=live`, and have a researcher judge the quality of the output.
2. **Hosting.** Use Postgres, serve the built front end (`npm run build`) behind HTTPS, and use a production SMTP provider.
3. **Security hardening.** Add rate limiting on sign-in and sign-up, and consider two-factor authentication for admins.
4. **Cost controls.** Cap records per run, and consider the Message Batches API (50% cheaper) for the monthly scans, since they are not urgent.
5. **SaaS layer.** Add subscriptions and billing for individual doctors, tiers by specialty count or proposals per month, and organisation accounts. Pricing decisions are needed first.
