# SupportFlow: AI Customer Support Automation Platform

A Python backend and automation engine (Phase 1) with a React and TypeScript support dashboard
(Phase 2). It takes in support tickets, analyses and routes them, drafts replies from a knowledge
base, and keeps a person in control of anything that reaches a customer or changes money or
accounts.

The default AI is a **deterministic offline mock**: transparent keyword rules and templates, not a
trained model. Outbound channels are **mocks**: nothing is delivered to anyone.

## Backend features

- Tickets: create, ingest (idempotent), update, search; five-state workflow; conversation history;
  internal notes; duplicate and related-ticket suggestions.
- Analysis: category, urgency, priority, sentiment, intents, order IDs, products, amounts, summary,
  refund/cancellation/complaint/escalation flags, each classification with confidence and reasons.
- Suggested replies built from ticket history and published articles; editable; retrieved excerpts
  are listed separately from the generated draft.
- Knowledge base with offline BM25 search; draft, published and archived states.
- Configurable routing rules, escalation, human-intervention detection, dry-run preview.
- Approvals for replies, refunds, cancellations and account changes; full audit log.
- Analytics: volume, category, priority, status, sentiment, response and resolution times,
  workload, automation and approval counts.

## Frontend features

| Section | What it does |
|---|---|
| Dashboard | totals, volume by day and channel, every status, priority, category, escalations, pending approvals, automation counts, recent activity |
| Support Inbox | search and filters, ticket creation and simulated inbound messages, conversation, internal notes, status/priority/category/team/assignee, urgency and sentiment badges, related and likely-duplicate tickets |
| Ticket analysis | classifications with heuristic confidence and reasons, intents, entities, flags, summary, rules dry run; labelled as deterministic mock AI |
| AI Reply Assistant | suggested drafts kept apart from retrieved knowledge; edit, save, discard, submit; every state says whether it was sent |
| Knowledge Base | browse, filter, ranked search, view, create and edit (role aware) |
| Automation Rules | view conditions and actions; supervisors create, edit, enable and disable |
| Approval Center | review, modify, approve, reject; separate confirmed send / record-completion step; history and audit trail |
| Analytics | categories, priorities, statuses, sentiment, workload, automation, approvals, response and resolution times (shown only when data exists) |
| Settings | signed-in agent and role, integration availability, agent list; admins add and deactivate agents |

Loading, empty, validation and error states are included. Layout adapts down to a 390px width.

## Architecture

```
supportflow/
  core/         standard library only: analysis, knowledge search, rules, service, schema
  persistence/  sqlite_repo.py (stdlib, default) | sqlalchemy_repo.py (PostgreSQL, optional)
  api/          one route table + dispatcher, served by fastapi_app.py or starlette_app.py
  data/         synthetic tickets and articles
migrations/     Alembic revision 0001 and the equivalent PostgreSQL SQL
tests/          pytest
docs/           openapi.json, response_examples.json
frontend/
  src/api/      typed client; endpoints.ts maps its functions to the 40 routes
  src/pages/    one module per section      src/components/  shared UI
  src/lib/      formatting, role and payload rules, hooks
  src/demo/     read-only snapshot fallback, kept apart from API code
  tests/        Node test runner            e2e/  API integration and browser workflow
  dist/         prebuilt app (static files)
```

`core/service.py` is the only place state changes, so permissions, workflow rules and audit entries
apply however it is called. The AI provider (`core/providers.py`) and channel adapters
(`core/channels.py`) are small interfaces.

## Setup

Python 3.12 or newer.

**Dashboard with the prebuilt frontend** (no Node needed): start the API as described below, then
in a second terminal from the project folder:

```bash
python -m http.server 5173 --bind 127.0.0.1 -d frontend/dist
```

Open **http://localhost:5173** (use `localhost`: it is the API's default allowed origin; for another
address set `SUPPORTFLOW_CORS_ORIGINS`). Sign in with a seeded account, or choose **Open read-only
demo** to look around without any server.

**Rebuilding the frontend** (Node 20 or newer; not tried from a clean `npm install` or on Windows):

```bash
cd frontend
npm install
npm run dev          # http://localhost:5173, rebuilds on change
npm run build        # writes dist/
npm run typecheck    # needs @types/react from npm install
npm test
```

**Offline demo, no packages needed:**

```bash
python -m supportflow.cli demo
```

**API with SQLite** (needs `pydantic`, `PyJWT`, `uvicorn` and `starlette` or `fastapi`):

```bash
export SUPPORTFLOW_SECRET_KEY='<32+ random characters>'
export SUPPORTFLOW_SEED_PASSWORD='<10+ characters>'
python -m supportflow.cli seed
python -m supportflow.api.server          # http://127.0.0.1:8000, spec at /openapi.json
```

PowerShell: use `$env:SUPPORTFLOW_SECRET_KEY = '...'`. The `.env` file is not loaded automatically.

The server uses FastAPI (with `/docs`) if installed, otherwise Starlette.

Seeded logins, all with your seed password: `admin@supportflow.example` (admin),
`sam@supportflow.example` (supervisor), `alex@supportflow.example` (agent).

**PostgreSQL** (not yet executed, see PROJECT_REPORT.md):

```bash
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/supportflow
alembic upgrade head
python -m supportflow.cli seed
```

## Demo walkthrough (dashboard)

1. Sign in as `alex@supportflow.example`. In **Support Inbox** open "Charged twice for my order".
2. **Analysis** tab: category, priority, sentiment, reasons, order ID; run the rules dry run.
3. **AI Reply Assistant**: read the retrieved article, generate a suggestion, edit, **Save draft**.
4. **Submit for approval**. Under **Actions & approvals** request an account change.
5. Approve the reply, then **Send reply (simulated)** and confirm.
6. Sign in as `sam@supportflow.example`. In **Approval Center** add amount and currency to the
   proposed refund, **Approve with changes**, filter to Approved, **Mark completed** with a note.
7. Review the ticket's **Audit** tab.

**Demo mode** shows a saved snapshot of the synthetic data captured from the real API. It is
labelled on every screen, refuses all changes, and has no ranked article search. Regenerate it with
`python frontend/scripts/capture_demo.py`.

## Demo walkthrough (API)

1. Log in as the agent; `POST /api/tickets` with a refund complaint.
2. Read the returned category, priority, team and escalation.
3. `POST /api/tickets/{id}/suggestions`, edit the draft, submit it.
4. Approve it, then execute it. Only execution "sends" (to the mock outbox).
5. As the supervisor, add an amount to the proposed refund, approve, and record completion.
6. Review `/api/audit?ticket_id={id}` and `/api/analytics`.

## Safety model

| Action | Who decides | What execution does |
|---|---|---|
| Customer reply | any agent | sends through the channel adapter (mock) |
| Refund, cancellation, account change | supervisor or admin, not the person who asked | records that a person did it elsewhere |

Automation can analyse, route, raise priority, escalate and *propose*. It cannot approve or execute.
A new customer message, or resolving the ticket, supersedes unsent replies.

## Data protection

Card numbers (Luhn-checked) and disclosed passwords or tokens in customer text are masked before
storage. Logs and audit entries carry identifiers, not message text. Validation errors do not echo
input. Passwords are hashed with scrypt. If the optional external AI is enabled, ticket text is
redacted first; redaction is pattern based and cannot catch every personal detail.

## Optional external AI

`SUPPORTFLOW_AI_PROVIDER=openai-compatible` with `LLM_API_KEY` and `LLM_MODEL` uses it for reply
drafts only. Analysis stays local. Failures fall back to the offline draft. Never exercised against
a real service.

## Checks

```bash
python -m pytest -rs
ruff check . && ruff format --check .
cd frontend && npm test && npm run test:integration && cd ..
python frontend/e2e/e2e_workflow.py    # Python Playwright with Chromium; uses ports 8000 and 5173
scripts/check_postgres.sh postgresql://user@host:port/empty_scratch_db   # needs psql, bash
```

## Limitations

- Analysis is deterministic, English-only keyword logic, not real AI. Confidence values are
  heuristic scores, not calibrated probabilities.
- Replies come from templates and knowledge excerpts. External AI and message delivery are mock
  only; nothing reaches a real customer.
- The API was verified with the **Starlette fallback**. The FastAPI adapter is unverified.
- The SQLAlchemy repository, Alembic migrations and application-to-PostgreSQL use are unverified.
  The application's verified persistence is the standard-library SQLite repository.
- The frontend was built with esbuild, not Vite. The type check with real React types was not run
  because `@types/react` was unavailable; an offline check with minimal stand-in types passed and
  does not validate JSX props.
- Nothing was run on Windows. Browser checks used headless Chromium on Linux only; no screen
  reader or formal accessibility audit.
- The sign-in token is kept in the tab's session storage. Approvals, rules, articles and agents
  are unpaginated, and the Approval Center trail covers the latest 200 audit entries.
