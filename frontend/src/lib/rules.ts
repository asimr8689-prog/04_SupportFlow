// Client-side mirrors of backend permissions and validation. The server remains authoritative.
import type { Agent, Approval, ApprovalKind, Article, Payload, Role, RuleActions, RuleConditions } from "../api/types";
import { label } from "./format";

const RANK: Record<Role, number> = { agent: 1, supervisor: 2, admin: 3 };
export const hasRole = (agent: Agent, role: Role) => RANK[agent.role] >= RANK[role];
export const isSensitive = (kind: ApprovalKind) => kind !== "send_reply";

/** Returns why this person cannot approve, or null if they can. */
export function approveBlock(agent: Agent, approval: Approval): string | null {
  if (!isSensitive(approval.kind)) return null;
  if (!hasRole(agent, "supervisor")) return "Supervisor or admin approval required.";
  if (approval.requested_by === agent.email) return "A different person must approve your own request.";
  return null;
}
export function rejectBlock(agent: Agent, approval: Approval): string | null {
  return isSensitive(approval.kind) && !hasRole(agent, "supervisor") ? "Supervisor or admin decision required." : null;
}
export function executeBlock(agent: Agent, approval: Approval): string | null {
  if (approval.status !== "approved") return "Only approved actions can be executed.";
  return isSensitive(approval.kind) && !hasRole(agent, "supervisor") ? "Supervisor or admin must record completion." : null;
}
export const canEditArticle = (agent: Agent, article: Article | null) =>
  !article || article.status === "draft" || hasRole(agent, "supervisor");

export const PAYLOAD_FIELDS: Record<ApprovalKind, { key: string; label: string; required: boolean; max: number; type?: "number" | "long" }[]> = {
  send_reply: [{ key: "body", label: "Reply text", required: true, max: 5000, type: "long" }],
  refund: [
    { key: "amount", label: "Amount", required: true, max: 12, type: "number" },
    { key: "currency", label: "Currency", required: true, max: 500 },
    { key: "order_id", label: "Order ID", required: false, max: 500 },
    { key: "note", label: "Note", required: false, max: 500 },
  ],
  cancellation: [
    { key: "subject_of_cancellation", label: "What is being cancelled", required: true, max: 500 },
    { key: "order_id", label: "Order ID", required: false, max: 500 },
    { key: "note", label: "Note", required: false, max: 500 },
  ],
  account_change: [
    { key: "change", label: "Requested change", required: true, max: 500 },
    { key: "note", label: "Note", required: false, max: 500 },
  ],
};

export type FormValues = Record<string, string>;

/** `complete` enforces the fields the server needs before approval. */
export function buildPayload(kind: ApprovalKind, values: FormValues, complete: boolean): { payload: Payload; errors: string[] } {
  const payload: Payload = {};
  const errors: string[] = [];
  for (const field of PAYLOAD_FIELDS[kind]) {
    const raw = (values[field.key] ?? "").trim();
    if (!raw) {
      if ((complete && field.required) || field.key === "body") errors.push(`${field.label} is required.`);
      continue;
    }
    if (field.type === "number") {
      const amount = Number(raw);
      if (!Number.isFinite(amount) || amount <= 0 || amount > 1_000_000) errors.push("Amount must be a number above 0 and at most 1,000,000.");
      else payload[field.key] = amount;
    } else if (raw.length > field.max) errors.push(`${field.label} must be at most ${field.max} characters.`);
    else payload[field.key] = raw;
  }
  if (complete && String(payload.body ?? "").toLowerCase().includes("[agent:")) errors.push("Remove the agent placeholder before approving the reply.");
  return { payload, errors };
}

export const toForm = (payload: Payload): FormValues =>
  Object.fromEntries(Object.entries(payload).map(([k, v]) => [k, String(v)]));

export function describeConditions(c: RuleConditions): string[] {
  const names: Record<string, string> = { keywords_any: "Text contains any of", intents_any: "Any intent of", needs_human: "Needs a person" };
  return Object.entries(c).map(([key, value]) =>
    `${names[key] ?? `${label(key)} is`}: ${Array.isArray(value) ? value.map((v: string) => (key === "keywords_any" ? `“${v}”` : label(v))).join(", ") : value ? "yes" : "no"}`,
  );
}
export function describeActions(a: RuleActions): string[] {
  const out: string[] = [];
  if (a.assign_team) out.push(`Assign to ${label(a.assign_team)} team`);
  if (a.set_priority) out.push(`Raise priority to ${label(a.set_priority)}`);
  if (a.escalate) out.push("Escalate");
  if (a.require_human) out.push("Require a person");
  if (a.propose_approval) out.push(`Propose ${label(a.propose_approval).toLowerCase()} (needs approval)`);
  return out;
}
export const splitList = (text: string) => text.split(",").map((s) => s.trim()).filter(Boolean);

export function validateEmail(value: string) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim()) ? null : "Enter a valid email address.";
}
