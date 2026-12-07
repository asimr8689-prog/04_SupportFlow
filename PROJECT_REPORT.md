# SupportFlow: Project Report

Overall status: **In Progress**. Phases 1 and 2 are delivered; framework, database and production
integrations remain unverified. Tracker entry: global Project ID **81**, **AI Automation
Engineering 04**.

# Phase 2: frontend, integration and delivery (2026-12-03)

## Implemented

React 19 and TypeScript dashboard with all nine sections (see README), a typed client covering all
40 REST routes, sign-in and role-aware controls for the three roles, and a clearly labelled
read-only demo fallback. Phase 1 source and tests are unchanged; only the three documents and one
`.gitignore` line (`node_modules/`) were edited.

## Environment

Cloud Linux workspace, no network, nothing installed. Used: Node 22, React 19.2.8, esbuild 0.28.2,
TypeScript 6.0.3, Python 3.13 with Playwright and Chromium. Unavailable: Vite and `@types/react`.
The app uses esbuild, hash routing, CSS bar charts, and Node's test runner with server rendering.

## Verification results

| Check | Result |
|---|---|
| Frontend production build (esbuild) | passed |
| Type check with offline stand-in React types | passed (does not validate JSX props) |
| Frontend tests (`node --test`) | **16 passed, 0 failed** |
| API integration over real HTTP through the frontend client | passed: **40 of 40 routes** returned success, with 401, 403, 404, 409 and 422 refusals checked |
| Browser end-to-end against the real API (headless Chromium, Starlette, SQLite file) | **21 of 21 steps passed** |
| Existing backend tests | **69 passed, 3 skipped, 0 failed** |
| `ruff check`, `ruff format --check` | passed |

The browser run covers: open a ticket, view analysis, inspect a knowledge article, generate a
suggestion, edit and save it (checked after reload), submit actions for approval, role refusals,
approve and send through the mock channel, supervisor refund approval and completion, rejection,
audit history, knowledge and rule editing, admin agent management, 390px layout and demo mode.
While writing it, one step failed intermittently because the script changed views before an
approval request had finished; the script now waits.

## NOT RUN

| Check | Reason |
|---|---|
| Type check with real React types (attempted; stops on missing type packages) | `@types/react` not installed |
| `npm install`, `npm run dev` | no network; dev server not exercised |
| Browsers other than headless Chromium; accessibility audit | not available / not done |
| Anything on Windows | files were delivered, not executed there |
| FastAPI, SQLAlchemy, Alembic, app on PostgreSQL, external AI, real delivery | unchanged from Phase 1, see below |

# Phase 1: backend

## Implemented

All Phase 1 areas: ticket management, analysis, response assistance, knowledge base, automation and
routing, human approval, analytics, REST API (40 routes), authentication with three roles, SQLite
and SQLAlchemy repositories, Alembic revision, synthetic data (10 tickets, 10 articles, 14 rules).

## Environment

Cloud Linux workspace, Python 3.13. Present: pydantic 2.13.5, Starlette 1.7.0, uvicorn 0.54.0,
PyJWT 2.15.0, pytest 9.1.1, Ruff 0.16.9, PostgreSQL 16.15 server and psql.
Absent: FastAPI, SQLAlchemy, Alembic, httpx, a PostgreSQL Python driver. Nothing was installed.
Nothing was run on the Windows PC.

## Verification results

| Check | Result |
|---|---|
| `pytest` | **69 passed, 3 skipped, 0 failed** |
| `ruff check`, `ruff format --check` | passed |
| Core engine and demo with site-packages removed (`python -I -S`) | passed (in the test suite) |
| HTTP API over a real localhost socket (uvicorn, Starlette adapter) | passed (6 tests) |
| `cli seed` + `api.server` on a file database, login and analytics with curl | passed |
| `migrations/sql/0001_initial.postgresql.sql` applied to PostgreSQL 16 | passed, 9 tables |
| PostgreSQL constraint probes (status check, two uniques, two foreign keys) | 5/5 passed |
| Alembic revision columns against the schema description | passed, **static parse only** |

## NOT RUN

| Check | Reason |
|---|---|
| FastAPI adapter and `/docs` (1 test skipped) | FastAPI, httpx not installed |
| SQLAlchemy repository (1 test skipped) | SQLAlchemy not installed |
| Alembic upgrade and downgrade (1 test skipped) | Alembic not installed |
| Application running against PostgreSQL | no SQLAlchemy or driver; only the SQL file was applied |
| External AI provider against a real service | no network; tested with a fake transport |
| Real email, chat or web delivery | only mock adapters exist |
| Python 3.12 specifically | only 3.13 available; Ruff targets 3.12 |
| Anything on Windows | files were delivered, not executed there |
| Load, concurrency and security testing | out of scope |

## Not measured

Classification quality has no benchmark. Tests show the rules behave as designed on hand-written
examples; they do not show accuracy on real support traffic.

## Design decisions

- FastAPI was unavailable, so both adapters share one dispatcher and route table. The tested
  Starlette path runs the same endpoint code the FastAPI adapter registers.
- OpenAPI is generated from the route table and pydantic request models.
- The stdlib SQLite repository makes the engine runnable without an ORM; both repositories read one
  table description. The Alembic revision is a frozen copy: later changes need new revisions.
- Approval and execution are separate steps, so nothing is sent as a side effect of a decision.

## To close the gaps

With `requirements-dev.txt` installed: run `pytest -rs` (expect no skips), `alembic upgrade head`
on PostgreSQL, seed, start the server (FastAPI is picked automatically) and repeat the walkthrough.
