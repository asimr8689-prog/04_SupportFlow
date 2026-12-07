import assert from "node:assert/strict";
import { test } from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { createApi } from "../src/api/endpoints";
import type { Agent, Approval, Article, Meta, TicketDetail } from "../src/api/types";
import { ApprovalCard } from "../src/components/ApprovalCard";
import { Badge, BarList, Confidence, ProviderTag } from "../src/components/ui";
import snapshot from "../src/demo/snapshot.json";
import { demoTransport, type Snapshot } from "../src/demo/transport";
import { AppContext } from "../src/lib/context";
import { parseRoute } from "../src/lib/hooks";
import { approveBlock, buildPayload, canEditArticle, describeActions, describeConditions, executeBlock, rejectBlock } from "../src/lib/rules";
import { AnalysisPanel } from "../src/pages/AnalysisPanel";
import { integrations } from "../src/pages/Settings";

const data = snapshot.responses as unknown as Record<string, unknown>;
const meta = data["/api/meta"] as Meta;
const agents = data["/api/agents"] as Agent[];
const alex = agents.find((a) => a.role === "agent")!;
const sam = agents.find((a) => a.role === "supervisor")!;
const refund = (data["/api/approvals"] as Approval[]).find((a) => a.kind === "refund")!;
const api = createApi(demoTransport(snapshot as unknown as Snapshot));
const render = (node: unknown, agent = alex) => renderToStaticMarkup(<AppContext.Provider value={{ api, agent, meta }}>{node as never}</AppContext.Provider>);

test("sensitive approvals need a different supervisor", () => {
  assert.match(approveBlock(alex, refund)!, /Supervisor/);
  assert.equal(approveBlock(sam, refund), null);
  assert.match(approveBlock(sam, { ...refund, requested_by: sam.email })!, /different person/);
  assert.ok(rejectBlock(alex, refund));
  assert.equal(approveBlock(alex, { ...refund, kind: "send_reply" }), null);
  assert.ok(executeBlock(sam, refund), "pending actions cannot be executed");
  assert.ok(executeBlock(alex, { ...refund, status: "approved" }));
  assert.equal(executeBlock(sam, { ...refund, status: "approved" }), null);
});

test("payload validation mirrors the server rules", () => {
  assert.deepEqual(buildPayload("refund", { order_id: "ORD-1" }, false).errors, []);
  assert.equal(buildPayload("refund", {}, true).errors.length, 2);
  assert.ok(buildPayload("refund", { amount: "-3" }, false).errors.length);
  assert.ok(buildPayload("refund", { amount: "abc" }, false).errors.length);
  assert.deepEqual(buildPayload("refund", { amount: "59.99", currency: "USD", junk: "x" }, true).payload, { amount: 59.99, currency: "USD" });
  assert.ok(buildPayload("send_reply", { body: " " }, false).errors.length);
  assert.ok(buildPayload("send_reply", { body: "Hi [agent: add]" }, true).errors.length);
});

test("article editing follows roles", () => {
  const article = (data["/api/knowledge"] as Article[])[0];
  assert.equal(canEditArticle(alex, { ...article, status: "published" }), false);
  assert.equal(canEditArticle(alex, { ...article, status: "draft" }), true);
  assert.equal(canEditArticle(sam, article), true);
});

test("rules are described in words", () => {
  assert.deepEqual(describeConditions({ priority: ["urgent"], needs_human: true }), ["Priority is: Urgent", "Needs a person: yes"]);
  assert.deepEqual(describeActions({ escalate: true, propose_approval: "refund" }), ["Escalate", "Propose refund (needs approval)"]);
});

test("hash routes are parsed safely", () => {
  assert.deepEqual(parseRoute("#/inbox/12"), { page: "inbox", id: 12 });
  assert.deepEqual(parseRoute(""), { page: "dashboard", id: null });
  assert.equal(parseRoute("#/inbox/1e3").id, null);
});

test("badges and charts carry text, not colour alone", () => {
  assert.match(renderToStaticMarkup(<Badge value="urgent" />), /Urgent/);
  const bars = renderToStaticMarkup(<BarList title="Priority" data={{ low: 0, urgent: 3 }} />);
  assert.match(bars, /<caption[^>]*>Priority/);
  assert.match(bars, />3</);
  assert.match(renderToStaticMarkup(<BarList title="x" data={{}} />), /No data yet/);
  assert.match(renderToStaticMarkup(<Confidence value={0.8} />), /80%/);
});

test("analysis is labelled as deterministic mock and shows reasons and entities", () => {
  const html = render(<AnalysisPanel ticket={data["/api/tickets/1"] as TicketDetail} onDone={() => {}} />);
  for (const text of [/Mock AI · deterministic/, /not a trained model/, /Order IDs/, /ORD-10482/, /Matched billing terms/, /Refund: yes/]) assert.match(html, text);
  assert.match(renderToStaticMarkup(<ProviderTag provider="openai-compatible" />), /External provider/);
});

test("approval card disables approval for an agent on a refund", () => {
  const html = render(<ApprovalCard approval={refund} onChanged={() => {}} />);
  assert.match(html, /Supervisor approval required/);
  assert.match(html, /<button[^>]*btn-primary[^>]*disabled[^>]*>Approve</);
  assert.doesNotMatch(html, /Mark completed/);
});

test("settings never claim unverified integrations work", () => {
  const rows = integrations(meta, "api");
  assert.ok(rows.filter((r) => r.state === "Mock only").length >= 3);
  assert.equal(rows.find((r) => r.name.startsWith("PostgreSQL"))!.state, "Unverified");
});
