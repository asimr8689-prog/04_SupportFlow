import { useEffect, useState } from "react";
import { Badge, Empty, ErrorNote, Field, Loaded, PageHeader, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { dateTime, label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { validateEmail } from "../lib/rules";
import { TicketDetailView } from "./TicketDetail";

const PAGE = 25;

export function Inbox({ id }: { id: number | null }) {
  const { api, meta } = useApp();
  const [filters, setFilters] = useState({ q: "", status: "", priority: "", category: "", team: "", sentiment: "", escalated: "" });
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [creating, setCreating] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => { setFilters((f) => (f.q === search ? f : { ...f, q: search })); }, 300);
    return () => clearTimeout(timer);
  }, [search]);
  useEffect(() => setOffset(0), [filters]);
  const list = useLoad(() => api.tickets({ ...filters, limit: PAGE, offset }), [api, filters, offset]);
  const set = (key: keyof typeof filters) => (value: string) => setFilters({ ...filters, [key]: value });
  return (
    <>
      <PageHeader title="Support Inbox" actions={<button type="button" className="btn btn-primary" aria-expanded={creating} onClick={() => setCreating(!creating)}>{creating ? "Close form" : "New ticket"}</button>} />
      {creating && <NewTicket onCreated={(ticketId) => { setCreating(false); void list.reload(); window.location.hash = `#/inbox/${ticketId}`; }} />}
      <div className="filters" role="search">
        <Field label="Search">{(f) => <input id={f} type="search" maxLength={200} placeholder="Subject, customer, order, message…" value={search} onChange={(e) => setSearch(e.target.value)} />}</Field>
        <Select label="Status" empty="All" value={filters.status} onChange={set("status")} options={Object.keys(meta.statuses)} />
        <Select label="Priority" empty="All" value={filters.priority} onChange={set("priority")} options={meta.priorities} />
        <Select label="Category" empty="All" value={filters.category} onChange={set("category")} options={meta.categories} />
        <Select label="Assigned team" empty="All" value={filters.team} onChange={set("team")} options={meta.teams} />
        <Select label="Sentiment" empty="All" value={filters.sentiment} onChange={set("sentiment")} options={meta.sentiments} />
        <Select label="Escalated" empty="All" value={filters.escalated} onChange={set("escalated")} options={[{ value: "true", label: "Yes" }, { value: "false", label: "No" }]} />
      </div>
      <div className={`inbox ${id ? "has-detail" : ""}`}>
        <div className="ticket-list">
          <Loaded result={list} what="tickets">
            {(page) => page.items.length === 0 ? <Empty>No tickets match these filters.</Empty> : (
              <>
                <ul>
                  {page.items.map((t) => (
                    <li key={t.id}>
                      <a href={`#/inbox/${t.id}`} className={t.id === id ? "ticket active" : "ticket"} aria-current={t.id === id ? "true" : undefined}>
                        <strong>{t.subject}</strong>
                        <span className="muted">{t.customer_name} · {t.reference}</span>
                        <span className="row">
                          <Badge value={t.status} text={meta.statuses[t.status]} />
                          <Badge value={t.priority} text={`Priority: ${label(t.priority)}`} />
                          <Badge value={t.urgency} text={`Urgency: ${label(t.urgency)}`} />
                          <Badge value={t.sentiment} />
                          {t.escalated && <Badge tone="critical" text="Escalated" />}
                        </span>
                        <span className="muted">{label(t.category)} · {label(t.team)} team · {dateTime(t.created_at)}</span>
                      </a>
                    </li>
                  ))}
                </ul>
                <div className="pager">
                  <button type="button" className="btn" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
                  <span>{page.offset + 1}–{page.offset + page.items.length} of {page.total}</span>
                  <button type="button" className="btn" disabled={offset + PAGE >= page.total} onClick={() => setOffset(offset + PAGE)}>Next</button>
                </div>
              </>
            )}
          </Loaded>
        </div>
        <div className="ticket-detail">
          {id ? <TicketDetailView key={id} id={id} onChanged={() => void list.reload()} /> : <Empty>Select a ticket to see its conversation, analysis and replies.</Empty>}
        </div>
      </div>
    </>
  );
}

function NewTicket({ onCreated }: { onCreated: (id: number) => void }) {
  const { api, meta } = useApp();
  const [v, setV] = useState({ customer_name: "", customer_email: "", customer_type: "standard", subject: "", description: "", channel: "web", mode: "manual", external_id: "" });
  const [problems, setProblems] = useState<string[]>([]);
  const action = useAction();
  const set = (key: keyof typeof v) => (value: string) => setV({ ...v, [key]: value });
  const inbound = v.mode === "inbound";
  const submit = () => {
    const errors = [
      !v.customer_name.trim() && "Customer name is required.",
      validateEmail(v.customer_email),
      !v.subject.trim() && "Subject is required.",
      !v.description.trim() && "Message is required.",
      inbound && !v.external_id.trim() && "External ID is required for inbound simulation.",
      inbound && v.channel === "phone" && "Inbound simulation supports web, email and chat only.",
    ].filter(Boolean) as string[];
    setProblems(errors);
    if (errors.length) return;
    const customer = { customer_name: v.customer_name, customer_email: v.customer_email, customer_type: v.customer_type, subject: v.subject };
    void action.run(async () => {
      const ticket = inbound
        ? (await api.ingest(v.channel as "web", { ...customer, message: v.description, external_id: v.external_id })).ticket
        : await api.createTicket({ ...customer, description: v.description, channel: v.channel });
      onCreated(ticket.id);
    });
  };
  const input = (key: keyof typeof v, text: string, max: number) => (
    <Field label={text}>{(f) => <input id={f} maxLength={max} value={v[key]} onChange={(e) => set(key)(e.target.value)} />}</Field>
  );
  return (
    <form className="card" noValidate onSubmit={(e) => { e.preventDefault(); submit(); }}>
      <h2>New ticket</h2>
      <div className="grid-fields">
        <Select label="Entry type" value={v.mode} onChange={set("mode")} options={[{ value: "manual", label: "Create ticket" }, { value: "inbound", label: "Simulate inbound message" }]} />
        <Select label="Channel" value={v.channel} onChange={set("channel")} options={meta.channels} />
        {input("customer_name", "Customer name", 100)}
        {input("customer_email", "Customer email", 254)}
        <Select label="Customer type" value={v.customer_type} onChange={set("customer_type")} options={meta.customer_types} />
        {inbound && input("external_id", "External ID (repeat sends are ignored)", 200)}
        {input("subject", "Subject", 200)}
      </div>
      <Field label="Message">{(f) => <textarea id={f} rows={4} maxLength={10000} value={v.description} onChange={(e) => set("description")(e.target.value)} />}</Field>
      {problems.length > 0 && <div className="alert alert-error" role="alert"><ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul></div>}
      <ErrorNote error={action.error} />
      <button type="submit" className="btn btn-primary" disabled={action.busy}>{action.busy ? "Submitting…" : "Submit"}</button>
    </form>
  );
}
