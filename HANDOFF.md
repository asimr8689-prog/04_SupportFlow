# SupportFlow Handoff

Phase 1 (backend) and Phase 2 (frontend, integration, ZIP, tracker row) are delivered. Project
status stays **In Progress** until the outstanding work below is verified.

## Final API integration

- `frontend/src/api/endpoints.ts` calls all 40 REST routes listed below; a test compares it with
  `docs/openapi.json`. Verified against the Starlette adapter with SQLite.
- Default API address `http://127.0.0.1:8000` (editable at sign-in); serve the app from
  `http://localhost:5173` for the default CORS origin.
- Bearer token held in session storage; a 401 returns to sign-in; data is re-fetched after a 409.
  UI role gating mirrors the server, which remains authoritative.
- Response types are hand-written in `frontend/src/api/types.ts` (the API has no response models),
  so update them with any backend response change.
- Demo mode (`frontend/src/demo/`) is a read-only snapshot and never mixes with API data.

## Outstanding work

1. With packages available: `pytest -rs` with no skips; verify FastAPI and `/docs`, the SQLAlchemy
   repository, `alembic upgrade head`, and the app running on PostgreSQL; rerun the integration and
   browser checks against that setup.
2. `npm install`, then `npm run typecheck` with real React types; fix anything it reports and keep
   the lock file.
3. Add response models and generate client types.
4. Run on Windows and in other browsers; accessibility review.
5. Real AI provider and real email, chat and web delivery (currently mock only).

## Conventions

- Base `http://127.0.0.1:8000`; JSON; header `Authorization: Bearer <token>`.
- Contracts: `docs/openapi.json` (requests) and `docs/response_examples.json` (real responses).
- Errors: `{"error": {"code", "message", "details"}}`; 400 bad_json, 401, 403, 404, 409 conflict
  (invalid state), 413, 422 validation (`details` = list of `{field, message}` or strings), 429,
  500, 502 delivery_failed. Unknown request fields are rejected. A 405 body is the same shape with
  code `http_error`.
- Timestamps are ISO 8601 UTC. IDs are integers. CORS default origin `http://localhost:5173`.
- `GET /api/meta` returns every enumeration, status labels and allowed transitions.

## Routes (role is "agent" unless noted)

| Method and path | Body / query | Returns |
|---|---|---|
| GET /health (public) | | `{status}` |
| POST /api/auth/login (public) | email, password | `access_token, expires_in, agent` |
| GET /api/auth/me, /api/meta, /api/agents | | agent, meta, agent[] |
| POST /api/agents (admin) | email, name, password, role, team | agent (201) |
| PATCH /api/agents/{id} (admin) | active | agent |
| GET /api/tickets | q, status, category, priority, sentiment, team, assignee_id, escalated, needs_human, limit≤200, offset | `{items,total,limit,offset}` |
| POST /api/tickets | customer_name, customer_email, subject, description, channel, customer_type, external_id? | ticket + possible_duplicates (201) |
| POST /api/channels/{web,email,chat}/ingest | external_id, customer_name, customer_email, subject, message | `{created, ticket}` |
| GET, PATCH /api/tickets/{id} | status, priority, category, team, assignee_id (null unassigns), subject, customer_type, escalated | ticket with `messages`, `analysis` |
| POST /api/tickets/{id}/messages | author_type `customer`\|`note`, body | message (201) |
| GET /api/tickets/{id}/related | | `{ticket_id, relation, similarity, reasons,…}[]` |
| POST /api/tickets/{id}/analyse | | ticket |
| GET /api/tickets/{id}/knowledge | | retrieved hits |
| GET, POST /api/tickets/{id}/suggestions | no body | suggestion(s) |
| PATCH /api/suggestions/{id} | body | suggestion |
| POST /api/suggestions/{id}/discard, /submit | | suggestion, approval (201) |
| GET /api/approvals | status, ticket_id | approval[] |
| POST /api/tickets/{id}/approvals | kind, payload | approval (201) |
| PATCH /api/approvals/{id} | payload (replaces) | approval |
| POST /api/approvals/{id}/approve | note, payload? | approval |
| POST /api/approvals/{id}/reject | note | approval |
| POST /api/approvals/{id}/execute | completion_note (required unless send_reply) | approval |
| GET, POST /api/knowledge | category, status / title, body, category, tags, status | article(s) |
| GET /api/knowledge/search | q, category, limit≤20 | hits |
| GET, PATCH /api/knowledge/{id} | any article field | article |
| GET /api/rules; POST, PATCH /api/rules[/{id}] (supervisor) | name, position, enabled, stop_processing, conditions, actions | rule(s) |
| GET /api/tickets/{id}/rules-preview | | dry-run outcome |
| GET /api/audit | ticket_id, action, limit, offset | entries, newest first |
| GET /api/analytics | | see examples |

## Contracts worth knowing

- **Approval payloads** (needed to approve in brackets): send_reply `{body [req]}`; refund
  `{amount [req], currency [req], order_id, note}`; cancellation
  `{subject_of_cancellation [req], order_id, note}`; account_change `{change [req], note}`.
- **Approval states:** pending → approved/rejected; approved → executing → executed/failed;
  pending or approved replies can become superseded. `failed` is final: request again.
- **Sensitive kinds** need supervisor or admin to approve and execute; requesters cannot approve
  their own. Rule-proposed ones arrive without an amount.
- **Suggestions:** `body` is what would be sent; `generated_body` is the original;
  `sources` is retrieved text; `warnings` must be shown. States: draft, submitted, sent,
  discarded, superseded. At most one open reply approval per ticket.
- **Rules:** conditions (all must hold) `category, priority, sentiment, customer_type,
  keywords_any, intents_any` (lists), `needs_human` (bool). Actions `assign_team, set_priority`
  (raise only), `escalate: true, require_human: true, propose_approval` (refund, cancellation,
  account_change). Lower `position` runs first; the first team assignment wins.
- **Manual edits** to team, priority or category are kept on re-analysis. Automation never lowers
  priority. Escalation stays until a supervisor clears it, and later messages can raise it again.
- **Roles for articles:** agents create and edit drafts; publishing or editing non-drafts needs
  supervisor.

## Known limitations

- Analysis is English-only keyword logic with heuristic confidence values, not calibrated
  probabilities. Expect misses on sarcasm, unusual phrasing and complex negation.
- FastAPI, SQLAlchemy, Alembic and live PostgreSQL use are unverified (PROJECT_REPORT.md).
- OpenAPI has no response schemas. Add response models before generating client types.
- Search, duplicate detection and analytics load all rows; fine for portfolio data, not at scale.
  Approvals, rules, articles and agents are unpaginated.
- All agents can see all tickets; no team-level access control.
- No password change or reset, token refresh or per-token revocation (deactivation does block).
  Login throttling is in memory, per process, and login timing could reveal whether an email exists.
- Customer data is not encrypted at rest; no retention or erasure tools. Names and emails are
  stored as given.
- A crash during execution can leave an approval in `executing`; it needs manual review.
- On PostgreSQL, simultaneous requests on one ticket are not fully serialised; approval claims are
  conditional, but a message arriving at the same instant as a submission could be missed.
- Rules are disabled, not deleted. A rejected refund, cancellation or account proposal is not
  proposed again by rules for that ticket; request it manually.
- No attachments, phone ingest route, background worker, SLA timers or Docker files.
