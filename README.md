# Innovastat Research Network

A subscription SaaS for individual researchers and doctors, in the same family as InnovaEvidence and
InnovaHospital. A client subscribes to a specialty. Every month an AI agent follows that specialty,
finds research gaps, ranks study ideas of any design, and writes full proposals for the strongest ones. The
Innovastat team reviews everything, and the client receives the approved proposals and a news and
guidelines briefing by e-mail. Accepted proposals become projects whose progress the client can follow.

**Clients never see gaps, ideas or draft proposals.** They see only what was e-mailed to them and
their own projects.

## How it works

```
 CLIENT            registers, picks a specialty and a plan, pays monthly or annually
                                        │
 AI AGENT          every month, for each specialty and subspecialty
 (automatic)       ├─ searches PubMed, ClinicalTrials.gov and the web
                   │  (guidelines, news, public dataset releases)
                   ├─ writes the news and guidelines briefing ───────────────┐
                   ├─ identifies research gaps                               │
                   ├─ suggests ideas and scores each one 1-10 on novelty,    │
                   │  publishability, strength and applicability             │
                   └─ writes a full proposal for the top 4 (set 3-5)         │
                                        │                                    │
 COORDINATOR       reviews, edits, asks the agent to rewrite or to           │
 (or admin)        answer a concern, assigns the client ─────────────────────┤
                                        │                                    │
 SUPERVISOR        approves · returns for minor changes · rejects ───────────┤
                                        │                                    │
 E-MAIL            proposals go in the client's next report               briefing goes to
                   (every 2 weeks, month or 2 months)                     every subscriber
                                        │
 CLIENT            Accept · Request changes · Decline   (buttons in the e-mail)
                   ├─ changes  → coordinator revises → supervisor → next report
                   ├─ decline  → offered to the next subscribed client
                   └─ accept   → the team registers a project
                                        │
 PROJECT           accepted → protocol → ethics approval → data collection → analysis
                   → manuscript writing → submitted → under review → published
                   (updated by hand; the client sees the stage and any notes shared with them)
```

### Gaps are gaps in the whole literature

A month's new publications only raise candidate questions. Before anything becomes a gap, the agent
searches all earlier work on that question (PubMed with no date limit, reviews first, plus registered
trials) and checks the candidate against it:

- **confirmed:** no study answers it;
- **partly addressed:** studies exist but leave a stated part open, and the gap is narrowed to that part;
- **already answered:** dropped.

Each gap keeps an **evidence report**: a synthesis of the current evidence, how the studies were
analysed, what this month's publications showed, the step-by-step path from earlier studies to the
unanswered question, and the main studies, each with its journal, publication date, summary,
strengths and limitations. The run's Sources tab lists the month's publications and the earlier
literature separately.

Every proposal opens with the same kind of evidence report, adding how the idea was derived and what
the study will add. It is reviewed with the proposal and sent to the client in the report e-mail.
Journal, date and title of each study are copied from the source record, and a study that is not among
the records the agent was given is removed, so the agent cannot cite a paper it did not read.

### Briefings

Every item in the monthly briefing carries its date, a full summary with the numbers the source gives,
a critical appraisal of the evidence (design, limitations, how much weight it deserves) and links to
the sources it rests on.

### Study types

Ideas are not limited to one design. The agent picks whichever answers the question best
(the list is in `backend/app/studies.py`):

- **Evidence synthesis:** systematic review with meta-analysis, systematic, scoping and narrative reviews
- **Observational:** retrospective and prospective cohorts, case-control, cross-sectional, surveys, case reports and case series, public dataset or registry analyses
- **Other designs:** randomized and pilot trials, diagnostic accuracy, prediction models, health economic evaluations, qualitative, mixed-methods, quality improvement

Every idea also records **where its data comes from** (published literature, the researcher's own
institution, new data collection, a public dataset, or a mix) and **what the researcher must have or
provide**, for example access to their hospital's records for a given patient group. The coordinator
sees this when choosing the client, and the proposal the client receives has a section
"What you would need to provide".

On request, the agent also:

- **writes the proposal for any other idea** on the ranked list ("Prepare proposal");
- **checks an idea the team brings**: it searches for existing work, assesses validity and novelty,
  gives a verdict (proceed / revise / do not proceed), scores the idea and adds it to the list;
- **answers a concern** about a proposal, with recommended changes.

## Roles

| Role | What they do |
|---|---|
| **Client** | Subscribes, chooses how often to get the report, answers proposals, follows their projects, reads sent briefings. |
| **Project coordinator** | First reviewer for the specialties assigned to them. Edits, asks the agent for rewrites, assigns clients, sends reports early, registers projects and updates progress. |
| **Supervisor** | One person for all specialties. Final decision on every proposal and briefing. |
| **Administrator** | Everything a coordinator can do, in any specialty, plus accounts, plans, subscriptions, specialties and failed background jobs. |

Each specialty has one coordinator (a coordinator or an administrator); a subspecialty uses its
parent's unless it has its own. Review rules are enforced by the API (`backend/app/pipeline.py`),
and every decision, including the client's, is kept in an audit trail.

| Status | Who acts | Decisions |
|---|---|---|
| With coordinator / client asked for changes | Coordinator of the specialty | approve → supervisor, reject, edit, ask the agent to rewrite |
| With supervisor | Supervisor | approve, return for minor changes (comment required), reject (comment required) |
| Approved | — | waits for the client's next report (or "Send report now") |
| Sent to client | Client | accept, request changes (comment required), decline |

An idea is offered to **one client at a time**. A client subscribed to a main specialty is eligible
for its subspecialties too; a client subscribed to a subspecialty gets only that one.

## Subscriptions and payment

Plans (name, monthly or yearly, price, currency) are managed by the administrator on the
**Specialties & team** page. The two seeded plans have no price yet: set them there.

- `BILLING_MODE=manual` (default): the client picks a plan, the administrators are notified, and an
  administrator activates the subscription once payment is arranged (or gives complimentary access).
- `BILLING_MODE=stripe`: the client pays by card through Stripe Checkout, and manages their card,
  invoices and cancellation in Stripe's customer portal. Stripe's signed webhooks keep the
  subscription status in step (paid, payment failed, cancelled).

When a subscription lapses, the client can still sign in and follow their registered projects, but
receives no new proposals or briefings.

**To turn on Stripe:** create a product with a monthly and a yearly price in Stripe, paste each price
ID (`price_…`) into the matching plan, add a webhook endpoint for
`https://<your-domain>/api/billing/webhook` with the events `checkout.session.completed`,
`customer.subscription.updated`, `customer.subscription.deleted` and `invoice.payment_failed`, and set
`BILLING_MODE=stripe`, `STRIPE_SECRET_KEY` and `STRIPE_WEBHOOK_SECRET`.

## Screenshots

| | |
|---|---|
| ![Sign-up](docs/screenshots/1-signup.png) | ![Dashboard](docs/screenshots/2-dashboard.png) |
| ![Ranked ideas](docs/screenshots/3-ranked-ideas.png) | ![Checking the team's own idea](docs/screenshots/4-own-idea-check.png) |
| ![Coordinator's queue](docs/screenshots/5-queue.png) | ![Briefing review](docs/screenshots/6-briefing.png) |
| ![Proposal review](docs/screenshots/7-proposal-review.png) | ![Clients and subscriptions](docs/screenshots/8-clients.png) |
| ![Page behind the e-mail buttons](docs/screenshots/9-email-reply-page.png) | ![Project progress, team view](docs/screenshots/10-project-team-view.png) |
| ![Client's projects](docs/screenshots/11-client-projects.png) | ![Client's briefing](docs/screenshots/12-client-briefing.png) |
| ![Specialties, team and plans](docs/screenshots/13-specialties-team-plans.png) | |

(Screenshots use the offline demo mode, so the content is placeholder text.)

## Architecture

- **Backend:** Python, FastAPI, SQLAlchemy (SQLite by default, Postgres via `DATABASE_URL`), Alembic migrations (applied at start-up), and APScheduler (monthly run; daily check for reports that are due).
- **Background jobs** (`backend/app/jobs.py`): every AI step and e-mail is a job stored in the database, run by a worker thread in the API process (or `python -m app.worker` with `WORKER_ENABLED=false` on the API). Failures are retried up to 3 times with backoff; jobs that still fail appear on the administrator's dashboard with a Retry button.
- **AI agent** (`backend/app/ai/`): Claude (`claude-opus-5-5`) through the official `anthropic` SDK. Each step is a structured-output call (Pydantic schemas in `schemas.py`), so the output is always valid, typed JSON. The agent is told to cite only the records it was given.
- **Sources** (`backend/app/literature/` and the agent's web search):
  - PubMed via NCBI E-utilities, and ClinicalTrials.gov API v2.
  - **Web search** for guidelines, news and public datasets, using Claude's web search tool. Each specialty has an editable list of guideline bodies and datasets to watch. Only URLs the search actually returned are kept as sources.
  - PROSPERO: **off by default.** It has no documented public API. The client is pluggable (`PROSPERO_ENABLED`, `PROSPERO_SEARCH_URL`); confirm access with CRD before enabling it.
  - Each source fails independently, and failures are shown on the run.
- **E-mail** (`backend/app/emails.py`): reports and briefings are sent as text and HTML. Each proposal in a report has its own single-use reply link; opening it changes nothing until the client confirms on the page.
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

`python -m app.seed` creates demo data. Every account has the password `innovastat-demo` (change it with `SEED_DEMO_PASSWORD`):

| Account | Role |
|---|---|
| `admin@innovastat.example` | Administrator (coordinates Oncology) |
| `sara@innovastat.example` | Project coordinator (Cardiology, Heart failure, Endocrinology) |
| `hany@innovastat.example` | Supervisor |
| `omar@example.org` | Client, Cardiology, active |
| `lina@example.org` | Client, Heart failure (a Cardiology subspecialty), active |
| `youssef@example.org` | Client, Endocrinology, active |
| `mona@example.org` | Client, Oncology, subscription not started |

For a real deployment, skip the demo seed and create the first administrator, then use the set-password link it prints:

```bash
cd backend && python -m app.seed --admin you@yourcompany.com "Your Name"
```

> If you ran an earlier version, delete `backend/innovastat.db` once: the database layout changed.

By default the app runs fully **offline**: `AI_MODE=mock` and `LITERATURE_MODE=mock` use sample data,
and e-mails are written to the server log, so you can click through the whole flow (reply links
included). To use the real agent, real sources and e-mail, create `backend/.env`:

```env
AI_MODE=claude
LITERATURE_MODE=live
ANTHROPIC_API_KEY=...            # or run `ant auth login` once on this machine
NCBI_API_KEY=...                 # optional; raises PubMed's rate limit from 3 to 10 requests/s
NCBI_EMAIL=research@yourco.com   # NCBI asks API users to identify themselves

APP_BASE_URL=https://app.yourco.com   # used in links inside e-mails
SMTP_HOST=smtp.yourprovider.com
SMTP_PORT=587
SMTP_USERNAME=...
SMTP_PASSWORD=...
MAIL_FROM=Innovastat <research@yourco.com>

BILLING_MODE=stripe              # leave out for manual activation
STRIPE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
```

Other settings (see `backend/app/config.py`): `TOP_PROPOSALS` (default 4), `WEB_SEARCH_ENABLED`,
`WEB_SEARCH_MAX_USES`, `AI_MODEL`, `AI_EFFORT`, `PUBMED_MAX_RESULTS`, `CTGOV_MAX_RESULTS`,
`SCHEDULER_ENABLED`, `SCAN_DAY_OF_MONTH`, `SCAN_HOUR_UTC`, `REPORT_HOUR_UTC`, `WORKER_ENABLED`,
`ALLOW_CLIENT_SIGNUP`, `RATE_LIMIT_ENABLED`, `STATIC_DIR`, `SESSION_DAYS`, `INVITE_DAYS`, `DATABASE_URL`, `CORS_ORIGINS`.

After changing a model, create a migration with `cd backend && alembic revision --autogenerate -m "..."`.

### Tests

```bash
cd backend && python -m pytest
```

The 37 tests cover the monthly run and ranking, the coordinator → supervisor → report → client →
project path, what clients can and cannot see, declines and change requests, on-request proposals,
validity checks and concerns, briefing delivery, report scheduling, manual and Stripe billing
(checkout request, webhook signature and events), sign-in, invites and roles, sign-in limits, job
retries, and the exact requests sent to Claude, including web search (using a fake HTTP transport,
so no API calls).

To run the same suite on Postgres, set `TEST_DATABASE_URL=postgresql+psycopg://user:pass@host/dbname`
(an empty database; the tests drop and recreate its tables). GitHub Actions (`.github/workflows/ci.yml`)
runs the tests on SQLite and Postgres and builds the front end on every pull request.

## Prototype without a server

`npm run build:demo` (in `frontend/`) builds the public home page and the client area with sample
data held in the browser (`src/demo.ts`), into `frontend/dist-demo/`. It is a set of static files
that can be put on any web host to show the site to prospective clients. Nothing is sent or saved,
and the team's side is not included.

## Deploying

One Docker image runs the whole product: the API also serves the built website.

```bash
cp .env.example .env        # set POSTGRES_PASSWORD, APP_BASE_URL and the keys you have
docker compose up -d --build
docker compose exec app python -m app.seed --admin you@yourcompany.com "Your Name"
```

The site is then on port 8000, with its data in a Postgres volume. The last command prints a link to
set the first administrator's password. Put an HTTPS reverse proxy (Caddy, nginx, or your host's load
balancer) in front of port 8000, and set `APP_BASE_URL` and `CORS_ORIGINS` to the public address.

- Database migrations run by themselves at start-up.
- `GET /api/health` answers `{"ok": true}` when the API and database are up.
- Run **one** `app` container. The monthly scheduler and the sign-in limits live inside the process;
  with several copies the monthly run would be attempted by each (only one succeeds per specialty
  and month, but reports could be checked twice) and the limits would be counted separately.

### Security

- Passwords are hashed with scrypt. Only hashes of session, invite and reply tokens are stored, and the text of an e-mail is removed from the job queue once it is sent.
- Five wrong passwords lock an account for 15 minutes. Sign-up, password reset and reply links are
  limited per visitor address (`backend/app/ratelimit.py`).
- Stripe webhooks are accepted only with a valid signature.
- Responses carry `X-Content-Type-Options`, `X-Frame-Options: DENY` and `Referrer-Policy: no-referrer`.

## Before production

1. **Verify live mode.** Run one month for one specialty with `AI_MODE=claude` and `LITERATURE_MODE=live`, and have a coordinator judge the output. The Claude, PubMed, ClinicalTrials.gov, Stripe and SMTP integrations are tested against fakes only; none has been run against the real service yet.
2. **Set prices** on the plans, and test a Stripe payment end to end in Stripe's test mode.
3. **Hosting.** Choose a host, point a domain at it with HTTPS, set up a production SMTP provider, and schedule database backups.
4. **Legal.** Terms of service, privacy policy and refund policy for paying clients.
5. **Cost controls.** Each monthly run makes several Claude calls with web search per specialty. Cap records per run, and consider the Message Batches API (50% cheaper) for the steps that are not urgent.
6. **Two-factor sign-in** for the team, if you want it.
