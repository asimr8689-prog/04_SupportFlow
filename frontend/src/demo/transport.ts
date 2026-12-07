// Read-only demo fallback. Data in snapshot.json was captured from the real Phase 1 API
// (scripts/capture_demo.py) using synthetic seed data. Nothing here talks to a server.
import { ApiError, type Method, type Query, type Transport } from "../api/client";
import type { Ticket } from "../api/types";

export interface Snapshot { captured_at: string; responses: Record<string, unknown> }

export const READ_ONLY = "Demo mode is read-only. Sign in to a running API to make changes.";

function filterTickets(items: Ticket[], query: Query) {
  const q = String(query.q ?? "").trim().toLowerCase();
  const exact = ["status", "category", "priority", "sentiment", "team", "assignee_id", "escalated", "needs_human"] as const;
  const rows = items.filter(
    (t) =>
      exact.every((k) => query[k] === undefined || query[k] === null || query[k] === "" || String(t[k]) === String(query[k])) &&
      (!q || [t.reference, t.subject, t.description, t.customer_name, t.customer_email].some((f) => f.toLowerCase().includes(q))),
  );
  const limit = Number(query.limit ?? 50);
  const offset = Number(query.offset ?? 0);
  return { items: rows.slice(offset, offset + limit), total: rows.length, limit, offset };
}

function filterRows(rows: Record<string, unknown>[], query: Query, keys: string[]) {
  return rows.filter((r) => keys.every((k) => !query[k] || String(r[k]) === String(query[k])));
}

export function demoTransport(snapshot: Snapshot): Transport {
  return {
    mode: "demo",
    async request<T>(method: Method, path: string, options: { query?: Query } = {}) {
      if (method !== "GET") throw new ApiError(0, "demo_read_only", READ_ONLY);
      const query = options.query ?? {};
      if (path === "/api/knowledge/search") {
        throw new ApiError(0, "demo_unavailable", "Ranked article search needs the live API. Browse the list instead.");
      }
      const data = snapshot.responses[path];
      if (data === undefined) throw new ApiError(404, "not_found", "This item is not part of the demo snapshot.");
      const copy = structuredClone(data) as never;
      if (path === "/api/tickets") return filterTickets((copy as { items: Ticket[] }).items, query) as T;
      if (path === "/api/approvals") return filterRows(copy, query, ["status", "ticket_id"]) as T;
      if (path === "/api/knowledge") return filterRows(copy, query, ["category", "status"]) as T;
      if (path === "/api/audit") {
        const rows = filterRows(copy, query, ["ticket_id", "action"]);
        const offset = Number(query.offset ?? 0);
        return rows.slice(offset, offset + Number(query.limit ?? 100)) as T;
      }
      return copy as T;
    },
  };
}
