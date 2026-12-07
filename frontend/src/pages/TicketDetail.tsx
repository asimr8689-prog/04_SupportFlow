import { useState } from "react";
import type { TicketDetail } from "../api/types";
import { AuditList } from "../components/AuditList";
import { Badge, Card, Empty, ErrorNote, Field, Loaded, Notice, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { dateTime, label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { hasRole } from "../lib/rules";
import { AnalysisPanel } from "./AnalysisPanel";
import { ActionsPanel, ReplyPanel } from "./ReplyPanel";

const TABS = ["Conversation", "Analysis", "AI Reply Assistant", "Actions & approvals", "Audit"] as const;

export function TicketDetailView({ id, onChanged }: { id: number; onChanged: () => void }) {
  const { api, meta } = useApp();
  const [tab, setTab] = useState<(typeof TABS)[number]>("Conversation");
  const result = useLoad(() => Promise.all([api.ticket(id), api.related(id)]), [api, id]);
  const refresh = async () => { await result.reload(); onChanged(); };
  return (
    <Loaded result={result} what="ticket">
      {([ticket, related]) => (
        <>
          <a className="back" href="#/inbox">← Back to list</a>
          <Card>
            <h2>{ticket.subject}</h2>
            <p className="muted">{ticket.reference} · {ticket.customer_name} &lt;{ticket.customer_email}&gt; · {label(ticket.customer_type)} customer · via {ticket.channel}</p>
            <div className="row">
              <Badge value={ticket.status} text={ticket.status_label} />
              <Badge value={ticket.priority} text={`Priority: ${label(ticket.priority)}`} />
              <Badge value={ticket.urgency} text={`Urgency: ${label(ticket.urgency)}`} />
              <Badge value={ticket.sentiment} text={`Sentiment: ${label(ticket.sentiment)}`} />
              {ticket.escalated && <Badge tone="critical" text="Escalated" />}
              {ticket.needs_human && <Badge tone="warning" text="Needs a person" />}
              {related.some((r) => r.relation === "likely_duplicate") && <Badge value="likely_duplicate" text="Possible duplicate" />}
            </div>
            {related.length > 0 && (
              <ul className="related" aria-label="Related and duplicate tickets">
                {related.map((r) => (
                  <li key={r.ticket_id}>
                    <Badge value={r.relation} /> <a href={`#/inbox/${r.ticket_id}`}>{r.reference}: {r.subject}</a>
                    <span className="muted"> {meta.statuses[r.status]} · {r.reasons.join(" ")}</span>
                  </li>
                ))}
              </ul>
            )}
            <Controls ticket={ticket} onDone={refresh} />
          </Card>
          <div className="tabs" role="tablist" aria-label="Ticket sections">
            {TABS.map((t) => <button key={t} type="button" role="tab" aria-selected={tab === t} className={tab === t ? "tab active" : "tab"} onClick={() => setTab(t)}>{t}</button>)}
          </div>
          <div role="tabpanel" aria-label={tab}>
            {tab === "Conversation" && <Conversation ticket={ticket} onDone={refresh} />}
            {tab === "Analysis" && <AnalysisPanel ticket={ticket} onDone={refresh} />}
            {tab === "AI Reply Assistant" && <ReplyPanel ticket={ticket} onDone={refresh} />}
            {tab === "Actions & approvals" && <ActionsPanel ticket={ticket} onDone={refresh} />}
            {tab === "Audit" && <TicketAudit id={ticket.id} version={ticket.updated_at} />}
          </div>
        </>
      )}
    </Loaded>
  );
}

function Controls({ ticket, onDone }: { ticket: TicketDetail; onDone: () => unknown }) {
  const { api, agent, meta } = useApp();
  const agents = useLoad(() => api.agents(), [api]);
  const action = useAction(onDone);
  const change = (body: Record<string, unknown>) => void action.run(() => api.updateTicket(ticket.id, body), "Ticket updated.");
  return (
    <>
      <div className="grid-fields">
        <Select label="Status" disabled={action.busy} value={ticket.status} onChange={(status) => change({ status })}
          options={[ticket.status, ...meta.transitions[ticket.status]].map((s) => ({ value: s, label: meta.statuses[s] }))} />
        <Select label="Priority" disabled={action.busy} value={ticket.priority ?? ""} onChange={(priority) => change({ priority })} options={meta.priorities} />
        <Select label="Category" disabled={action.busy} value={ticket.category ?? ""} onChange={(category) => change({ category })} options={meta.categories} />
        <Select label="Team" disabled={action.busy} value={ticket.team ?? ""} onChange={(team) => change({ team })} options={meta.teams} />
        <Select label="Assignee" disabled={action.busy} empty="Unassigned" value={ticket.assignee_id === null ? "" : String(ticket.assignee_id)}
          onChange={(v) => change({ assignee_id: v ? Number(v) : null })}
          options={(agents.data ?? []).filter((a) => a.active || a.id === ticket.assignee_id).map((a) => ({ value: String(a.id), label: `${a.name} (${a.role})` }))} />
      </div>
      <div className="row">
        {ticket.escalated
          ? <button type="button" className="btn" disabled={action.busy || !hasRole(agent, "supervisor")} title={hasRole(agent, "supervisor") ? undefined : "Supervisor role required"} onClick={() => change({ escalated: false })}>Clear escalation (supervisor)</button>
          : <button type="button" className="btn" disabled={action.busy} onClick={() => change({ escalated: true })}>Escalate</button>}
      </div>
      <ErrorNote error={action.error ?? agents.error} />
      <Notice>{action.notice}</Notice>
    </>
  );
}

function Conversation({ ticket, onDone }: { ticket: TicketDetail; onDone: () => unknown }) {
  const { api } = useApp();
  const [body, setBody] = useState("");
  const [type, setType] = useState("note");
  const action = useAction(onDone);
  return (
    <Card title="Conversation history">
      {ticket.messages.length === 0 && <Empty>No messages.</Empty>}
      <ol className="messages">
        {ticket.messages.map((m) => (
          <li key={m.id} className={`message ${m.author_type}`}>
            <div className="muted">
              <strong>{m.author_name}</strong> · {m.author_type === "note" ? "Internal note" : m.author_type === "agent" ? "Agent reply" : "Customer"} · {dateTime(m.created_at)}
              {m.delivery && <> · <span className="tag-mock">{m.delivery.simulated ? "Simulated delivery: not sent to anyone" : "Delivered"}</span></>}
            </div>
            <p>{m.body}</p>
          </li>
        ))}
      </ol>
      <form noValidate onSubmit={(e) => { e.preventDefault(); void action.run(() => api.addMessage(ticket.id, type as "note", body), "Added.").then((ok) => ok && setBody("")); }}>
        <Select label="Add" value={type} onChange={setType} options={[{ value: "note", label: "Internal note" }, { value: "customer", label: "Customer message (record inbound)" }]} />
        <Field label="Text">{(f) => <textarea id={f} rows={3} maxLength={10000} value={body} onChange={(e) => setBody(e.target.value)} />}</Field>
        <p className="hint">Replies to customers are not written here. Use the AI Reply Assistant, then approval.</p>
        <button type="submit" className="btn" disabled={action.busy || !body.trim()}>Add to conversation</button>
      </form>
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
    </Card>
  );
}

function TicketAudit({ id, version }: { id: number; version: string }) {
  const { api } = useApp();
  const result = useLoad(() => api.audit({ ticket_id: id, limit: 200 }), [api, id, version]);
  return (
    <Card title="Audit history (newest first)" actions={<button type="button" className="btn" onClick={() => void result.reload()}>Refresh</button>}>
      <Loaded result={result} what="audit history">{(entries) => <AuditList entries={entries} linkTickets={false} />}</Loaded>
    </Card>
  );
}
