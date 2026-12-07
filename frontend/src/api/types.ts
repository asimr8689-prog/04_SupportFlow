// Mirrors the Phase 1 service dictionaries (docs/response_examples.json, core/service.py).
export type Role = "agent" | "supervisor" | "admin";
export type Status = "open" | "in_progress" | "waiting_for_customer" | "resolved" | "closed";
export type Category = "billing" | "technical" | "account" | "shipping" | "returns" | "general";
export type Priority = "low" | "medium" | "high" | "urgent";
export type Sentiment = "negative" | "neutral" | "positive";
export type Channel = "email" | "web" | "chat" | "phone";
export type ApprovalKind = "send_reply" | "refund" | "cancellation" | "account_change";
export type ApprovalStatus =
  "pending" | "approved" | "rejected" | "executing" | "executed" | "failed" | "superseded";
export type ArticleStatus = "draft" | "published" | "archived";

export interface Agent {
  id: number; email: string; name: string; role: Role; team: string; active: boolean; created_at: string;
}
export interface Session { access_token: string; token_type: string; expires_in: number; agent: Agent }
export interface Meta {
  statuses: Record<Status, string>;
  transitions: Record<Status, Status[]>;
  categories: Category[];
  priorities: Priority[];
  sentiments: Sentiment[];
  teams: string[];
  channels: Channel[];
  customer_types: string[];
  approval_kinds: ApprovalKind[];
  ai_provider: string;
  channels_simulated: Record<string, boolean>;
}
export interface Ticket {
  id: number; reference: string; customer_name: string; customer_email: string; customer_type: string;
  subject: string; description: string; channel: Channel; external_id: string | null; status: Status;
  category: Category | null; priority: Priority | null; urgency: string | null; sentiment: Sentiment | null;
  team: string | null; assignee_id: number | null; needs_human: boolean; escalated: boolean;
  team_locked: boolean; priority_locked: boolean; category_locked: boolean;
  created_at: string; updated_at: string; first_response_at: string | null;
  resolved_at: string | null; closed_at: string | null;
}
export interface Delivery { delivery_id: string; channel: string; simulated: boolean }
export interface Message {
  id: number; ticket_id: number; author_type: "customer" | "agent" | "note"; author_name: string;
  body: string; delivery: Delivery | null; created_at: string;
}
export interface Scored { value: string; confidence: number; reasons: string[]; score?: number }
export interface AnalysisResult {
  category: Scored; urgency: Scored; priority: Scored; sentiment: Scored;
  intents: { intent: string; confidence: number; reason: string }[];
  entities: Record<string, string[]>;
  flags: { refund: boolean; cancellation: boolean; complaint: boolean; escalation: boolean };
  risks: string[]; summary: string; needs_human: boolean; human_reasons: string[];
}
export interface Analysis { id: number; ticket_id: number; provider: string; result: AnalysisResult; created_at: string }
export interface Related {
  ticket_id: number; reference: string; subject: string; status: Status;
  relation: "likely_duplicate" | "related"; similarity: number; reasons: string[];
}
export interface TicketDetail extends Ticket {
  status_label: string; messages: Message[]; analysis: Analysis | null; possible_duplicates?: Related[];
}
export interface Page<T> { items: T[]; total: number; limit: number; offset: number }
export interface Hit {
  article_id: number; title: string; category: Category; score: number; matched_terms: string[];
  excerpt: string; source: string;
}
export interface Suggestion {
  id: number; ticket_id: number; provider: string; generated_body: string; edited_body: string | null;
  sources: Hit[]; warnings: string[]; status: "draft" | "submitted" | "sent" | "discarded" | "superseded";
  last_message_id: number; edited_by: string | null; created_at: string; updated_at: string;
  body: string; ai_generated: boolean; auto_send: boolean;
}
export type Payload = Record<string, string | number>;
export interface Approval {
  id: number; ticket_id: number; kind: ApprovalKind; status: ApprovalStatus; payload: Payload;
  original_payload: Payload; suggestion_id: number | null; requested_by: string; requested_at: string;
  modified_by: string | null; decided_by: string | null; decided_at: string | null;
  decision_note: string | null; executed_by: string | null; executed_at: string | null;
}
export interface Article {
  id: number; title: string; body: string; category: Category; tags: string[]; status: ArticleStatus;
  created_by: string; created_at: string; updated_at: string;
}
export interface RuleConditions {
  category?: string[]; priority?: string[]; sentiment?: string[]; customer_type?: string[];
  keywords_any?: string[]; intents_any?: string[]; needs_human?: boolean;
}
export interface RuleActions {
  assign_team?: string; set_priority?: string; escalate?: true; require_human?: true; propose_approval?: string;
}
export interface Rule {
  id: number; name: string; position: number; enabled: boolean; stop_processing: boolean;
  conditions: RuleConditions; actions: RuleActions; created_at: string; updated_at: string;
}
export interface RulesPreview {
  team: string | null; priority: string; escalate: boolean; require_human: boolean;
  proposals: { kind: string; rule_id: number }[];
  fired: { rule_id: number; name: string; applied: string[] }[];
}
export interface AuditEntry {
  id: number; created_at: string; actor: string; actor_type: string; action: string; entity_type: string;
  entity_id: number | null; ticket_id: number | null; details: Record<string, unknown>;
}
export interface Duration {
  count: number; average_hours: number | null; median_hours: number | null;
  min_hours: number | null; max_hours: number | null;
}
export interface Analytics {
  volume: { total: number; active: number; by_day: Record<string, number>; by_channel: Record<string, number> };
  category: Record<string, number>; priority: Record<string, number>;
  status: Record<string, number>; sentiment: Record<string, number>;
  resolution_time: Duration; first_response_time: Duration;
  workload: {
    teams: Record<string, number>;
    agents: { agent_id: number; name: string; team: string; active_tickets: number }[];
    unassigned_to_agent: number;
  };
  automation: { rules_fired: Record<string, number>; actions: Record<string, number>; escalated_tickets: number; needs_human: number };
  approvals: Record<ApprovalStatus, number>;
  suggestions: { total: number; edited: number; sent: number };
}
