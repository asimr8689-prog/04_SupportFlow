// One function per Phase 1 route (supportflow/api/routes.py). No other paths are called.
import type { Query, Transport } from "./client";
import type * as T from "./types";

export function createApi(t: Transport) {
  const get = <R>(path: string, query?: Query) => t.request<R>("GET", path, { query });
  const post = <R>(path: string, body?: unknown) => t.request<R>("POST", path, { body });
  const patch = <R>(path: string, body: unknown) => t.request<R>("PATCH", path, { body });
  return {
    mode: t.mode,
    health: () => get<{ status: string }>("/health"),
    login: (email: string, password: string) => post<T.Session>("/api/auth/login", { email, password }),
    me: () => get<T.Agent>("/api/auth/me"),
    meta: () => get<T.Meta>("/api/meta"),
    agents: () => get<T.Agent[]>("/api/agents"),
    createAgent: (body: { email: string; name: string; password: string; role: T.Role; team: string }) =>
      post<T.Agent>("/api/agents", body),
    setAgentActive: (id: number, active: boolean) => patch<T.Agent>(`/api/agents/${id}`, { active }),
    tickets: (query: Query) => get<T.Page<T.Ticket>>("/api/tickets", query),
    createTicket: (body: Record<string, unknown>) => post<T.TicketDetail>("/api/tickets", body),
    ingest: (channel: "web" | "email" | "chat", body: Record<string, unknown>) =>
      post<{ created: boolean; ticket: T.TicketDetail }>(`/api/channels/${channel}/ingest`, body),
    ticket: (id: number) => get<T.TicketDetail>(`/api/tickets/${id}`),
    updateTicket: (id: number, body: Record<string, unknown>) => patch<T.TicketDetail>(`/api/tickets/${id}`, body),
    addMessage: (id: number, author_type: "customer" | "note", body: string) =>
      post<T.Message>(`/api/tickets/${id}/messages`, { author_type, body }),
    related: (id: number) => get<T.Related[]>(`/api/tickets/${id}/related`),
    analyse: (id: number) => post<T.TicketDetail>(`/api/tickets/${id}/analyse`),
    ticketKnowledge: (id: number) => get<T.Hit[]>(`/api/tickets/${id}/knowledge`),
    suggestions: (id: number) => get<T.Suggestion[]>(`/api/tickets/${id}/suggestions`),
    createSuggestion: (id: number) => post<T.Suggestion>(`/api/tickets/${id}/suggestions`),
    editSuggestion: (id: number, body: string) => patch<T.Suggestion>(`/api/suggestions/${id}`, { body }),
    discardSuggestion: (id: number) => post<T.Suggestion>(`/api/suggestions/${id}/discard`),
    submitSuggestion: (id: number) => post<T.Approval>(`/api/suggestions/${id}/submit`),
    approvals: (query: Query = {}) => get<T.Approval[]>("/api/approvals", query),
    requestApproval: (ticketId: number, kind: T.ApprovalKind, payload: T.Payload) =>
      post<T.Approval>(`/api/tickets/${ticketId}/approvals`, { kind, payload }),
    modifyApproval: (id: number, payload: T.Payload) => patch<T.Approval>(`/api/approvals/${id}`, { payload }),
    approve: (id: number, note: string, payload?: T.Payload) =>
      post<T.Approval>(`/api/approvals/${id}/approve`, payload ? { note, payload } : { note }),
    reject: (id: number, note: string) => post<T.Approval>(`/api/approvals/${id}/reject`, { note }),
    execute: (id: number, completion_note: string) =>
      post<T.Approval>(`/api/approvals/${id}/execute`, { completion_note }),
    articles: (query: Query = {}) => get<T.Article[]>("/api/knowledge", query),
    createArticle: (body: Record<string, unknown>) => post<T.Article>("/api/knowledge", body),
    searchArticles: (query: Query) => get<T.Hit[]>("/api/knowledge/search", query),
    article: (id: number) => get<T.Article>(`/api/knowledge/${id}`),
    updateArticle: (id: number, body: Record<string, unknown>) => patch<T.Article>(`/api/knowledge/${id}`, body),
    rules: () => get<T.Rule[]>("/api/rules"),
    createRule: (body: Record<string, unknown>) => post<T.Rule>("/api/rules", body),
    updateRule: (id: number, body: Record<string, unknown>) => patch<T.Rule>(`/api/rules/${id}`, body),
    rulesPreview: (ticketId: number) => get<T.RulesPreview>(`/api/tickets/${ticketId}/rules-preview`),
    audit: (query: Query = {}) => get<T.AuditEntry[]>("/api/audit", query),
    analytics: () => get<T.Analytics>("/api/analytics"),
  };
}
export type Api = ReturnType<typeof createApi>;
