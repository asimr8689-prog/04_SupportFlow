// Calls every Phase 1 route through the frontend's own client, over real HTTP.
import assert from "node:assert/strict";
import { ApiError, httpTransport } from "../src/api/client";
import { createApi, type Api } from "../src/api/endpoints";

const BASE = process.env.SF_API!;
const password = process.env.SF_PASSWORD!;
const hit = new Set<string>();

function client(token: string | null) {
  const t = httpTransport(BASE, () => token, () => {}, async (url, init) => {
    const response = await fetch(url, init);
    if (response.ok) hit.add(`${init?.method} ${new URL(String(url)).pathname.replace(/\/\d+(?=\/|$)/g, "/{id}")}`);
    return response;
  });
  return createApi(t);
}
async function signIn(who: string): Promise<Api> {
  const session = await client(null).login(`${who}@supportflow.example`, password);
  return client(session.access_token);
}
const fails = (work: Promise<unknown>, status: number) => assert.rejects(work, (e: ApiError) => e.status === status);

async function main() {
  const [agent, boss, admin] = [await signIn("alex"), await signIn("sam"), await signIn("admin")];
  assert.equal((await agent.health()).status, "ok");
  assert.equal((await agent.me()).role, "agent");
  assert.equal((await agent.meta()).ai_provider.startsWith("mock"), true);
  await fails(client(null).meta(), 401);

  const temp = await admin.createAgent({ email: "int@supportflow.example", name: "Int", password: "integration-pass-1", role: "agent", team: "billing" });
  assert.equal((await admin.setAgentActive(temp.id, false)).active, false);
  await fails(agent.setAgentActive(temp.id, true), 403);
  assert.ok((await agent.agents()).length >= 4);

  const ticket = await agent.createTicket({ customer_name: "Ina Test", customer_email: "ina@example.com", subject: "Refund for order ORD-55555", description: "I was charged twice and want a refund.", channel: "web" });
  const id = ticket.id;
  assert.equal(ticket.analysis!.result.flags.refund, true);
  for (const channel of ["web", "email", "chat"] as const) {
    const body = { external_id: `int-${channel}`, customer_name: "Ina Test", customer_email: "ina@example.com", subject: "Question", message: "Where is my parcel?" };
    assert.equal((await agent.ingest(channel, body)).created, true);
    assert.equal((await agent.ingest(channel, body)).created, false);
  }
  assert.equal((await agent.tickets({ q: "ORD-55555" })).total, 1);
  assert.equal((await agent.ticket(id)).id, id);
  assert.equal((await agent.updateTicket(id, { status: "in_progress" })).status, "in_progress");
  await agent.addMessage(id, "note", "Internal note");
  await agent.related(id);
  await agent.analyse(id);
  assert.ok((await agent.ticketKnowledge(id)).length > 0);

  const first = await agent.createSuggestion(id);
  await agent.discardSuggestion(first.id);
  const draft = await agent.createSuggestion(id);
  assert.equal((await agent.editSuggestion(draft.id, "Edited reply.")).body, "Edited reply.");
  assert.ok((await agent.suggestions(id)).length >= 2);
  assert.equal((await agent.ticket(id)).messages.filter((m) => m.author_type === "agent").length, 0, "nothing sent yet");
  const reply = await agent.submitSuggestion(draft.id);
  await fails(agent.execute(reply.id, ""), 409);
  await agent.approve(reply.id, "ok");
  assert.equal((await agent.execute(reply.id, "")).status, "executed");
  assert.equal((await agent.ticket(id)).messages.find((m) => m.author_type === "agent")!.delivery!.simulated, true);

  const refund = (await agent.approvals({ ticket_id: id })).find((a) => a.kind === "refund")!;
  await agent.modifyApproval(refund.id, { amount: 10, currency: "USD" });
  await fails(agent.approve(refund.id, ""), 403);
  await boss.approve(refund.id, "checked");
  await fails(boss.execute(refund.id, ""), 422);
  assert.equal((await boss.execute(refund.id, "Recorded in test ledger")).status, "executed");
  const change = await boss.requestApproval(id, "account_change", { change: "x" });
  await fails(boss.approve(change.id, ""), 403);
  assert.equal((await admin.reject(change.id, "no")).status, "rejected");

  const article = await agent.createArticle({ title: "Integration draft", body: "Zebra warranty text", category: "general", tags: [], status: "draft" });
  await fails(agent.updateArticle(article.id, { status: "published" }), 403);
  await boss.updateArticle(article.id, { status: "published" });
  assert.equal((await agent.article(article.id)).status, "published");
  assert.ok((await agent.articles({ status: "published" })).length > 0);
  assert.ok((await agent.searchArticles({ q: "zebra warranty" })).some((h) => h.article_id === article.id));

  await fails(agent.createRule({}), 403);
  const rule = await boss.createRule({ name: "Integration rule", position: 500, conditions: { keywords_any: ["zebra"] }, actions: { require_human: true } });
  assert.equal((await boss.updateRule(rule.id, { enabled: false })).enabled, false);
  assert.ok((await agent.rules()).length >= 15);
  await agent.rulesPreview(id);
  assert.ok((await agent.audit({ ticket_id: id })).some((e) => e.action === "approval.executed"));
  assert.ok((await agent.analytics()).volume.total >= 14);
  await fails(agent.ticket(999999), 404);

  console.log(`API integration passed: ${hit.size} distinct method+path routes returned success`);
  for (const route of [...hit].sort()) console.log("  " + route);
}
main().catch((error) => { console.error(error); process.exit(1); });
