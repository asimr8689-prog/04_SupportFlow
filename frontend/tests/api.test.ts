import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { test } from "node:test";
import { ApiError, httpTransport, queryString, toApiError, type Method, type Transport } from "../src/api/client";
import { createApi } from "../src/api/endpoints";
import snapshot from "../src/demo/snapshot.json";
import { demoTransport, type Snapshot } from "../src/demo/transport";

const openapi = JSON.parse(readFileSync(join(process.env.SF_ROOT!, "..", "docs", "openapi.json"), "utf8")) as {
  paths: Record<string, Record<string, unknown>>;
};
const contract = Object.entries(openapi.paths).flatMap(([path, ops]) =>
  Object.keys(ops).map((m) => `${m.toUpperCase()} ${path.replace(/\{[^}]+\}/g, "{id}")}`),
);

function recorder() {
  const calls: { method: Method; path: string; body?: unknown }[] = [];
  const t: Transport = {
    mode: "api",
    async request<T>(method: Method, path: string, o: { body?: unknown } = {}) {
      calls.push({ method, path, body: o.body });
      return {} as T;
    },
  };
  return { calls, api: createApi(t) };
}

test("every client call matches a documented route, and every documented route has a client call", async () => {
  const { calls, api } = recorder();
  for (const [name, fn] of Object.entries(api)) {
    if (typeof fn !== "function") continue;
    if (name === "ingest") for (const ch of ["web", "email", "chat"] as const) await api.ingest(ch, {});
    else await (fn as (...a: unknown[]) => Promise<unknown>)(7, "x", {});
  }
  const used = new Set(calls.map((c) => `${c.method} ${c.path.replace(/\/7(?=\/|$)/g, "/{id}")}`));
  assert.deepEqual([...used].filter((u) => !contract.includes(u)), [], "client calls an undocumented route");
  assert.deepEqual(contract.filter((c) => !used.has(c) && !c.endsWith("/openapi.json")), [], "route without client call");
});

test("query strings omit empty values", () => {
  assert.equal(queryString({ q: "", status: "open", team: undefined, escalated: false, offset: 0 }), "?status=open&escalated=false&offset=0");
  assert.equal(queryString({}), "");
});

test("API errors keep code, message and both detail shapes", () => {
  const a = toApiError(422, { error: { code: "validation_error", message: "Bad", details: [{ field: "email", message: "required" }, "other"] } });
  assert.deepEqual([a.status, a.code, a.details], [422, "validation_error", ["email: required", "other"]]);
  assert.equal(toApiError(500, null).code, "http_error");
});

test("transport sends the bearer token and reports 401 once signed in", async () => {
  let unauthorised = 0;
  let seen: RequestInit | undefined;
  const t = httpTransport("http://x/", () => "abc", () => unauthorised++, (async (url: string, init: RequestInit) => {
    seen = init;
    assert.equal(url, "http://x/api/tickets?q=a+b");
    return new Response(JSON.stringify({ error: { code: "unauthorised", message: "no" } }), { status: 401 });
  }) as unknown as typeof fetch);
  await assert.rejects(t.request("GET", "/api/tickets", { query: { q: "a b" } }), ApiError);
  assert.equal((seen!.headers as Record<string, string>).Authorization, "Bearer abc");
  assert.equal(unauthorised, 1);
});

test("an unreachable server gives a readable error", async () => {
  const t = httpTransport("http://x", () => null, () => {}, (async () => { throw new TypeError("fetch failed"); }) as unknown as typeof fetch);
  await assert.rejects(t.request("GET", "/health"), (e: ApiError) => e.code === "network_error" && /Cannot reach/.test(e.message));
});

test("demo fallback reads and filters the snapshot but refuses every write", async () => {
  const api = createApi(demoTransport(snapshot as unknown as Snapshot));
  assert.equal(api.mode, "demo");
  const all = await api.tickets({ limit: 200 });
  const billing = await api.tickets({ category: "billing" });
  assert.ok(billing.total > 0 && billing.total < all.total);
  assert.ok(billing.items.every((t) => t.category === "billing"));
  assert.ok((await api.approvals({ status: "pending" })).every((a) => a.status === "pending"));
  assert.equal((await api.ticket(1)).id, 1);
  for (const write of [() => api.createSuggestion(1), () => api.approve(1, ""), () => api.updateRule(1, {}), () => api.login("a", "b")]) {
    await assert.rejects(write(), (e: ApiError) => e.code === "demo_read_only");
  }
});

test("demo snapshot holds no credentials", () => {
  assert.doesNotMatch(JSON.stringify(snapshot), /password_hash|access_token|scrypt\$|Bearer /);
});
