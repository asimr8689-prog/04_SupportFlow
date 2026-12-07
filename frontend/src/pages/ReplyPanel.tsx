import { useEffect, useState } from "react";
import type { ApprovalKind, Hit, Suggestion, TicketDetail } from "../api/types";
import { ApprovalCard, PayloadFields } from "../components/ApprovalCard";
import { Badge, Card, Empty, ErrorNote, Field, Loaded, Notice, ProviderTag, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { dateTime, label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { buildPayload, type FormValues } from "../lib/rules";

export function HitList({ hits }: { hits: Hit[] }) {
  if (!hits.length) return <Empty>No matching published articles.</Empty>;
  return (
    <ul className="hits">
      {hits.map((h) => (
        <li key={h.article_id}>
          <a href={`#/knowledge/${h.article_id}`}><strong>{h.title}</strong></a>
          <span className="muted"> {label(h.category)} · relevance score {h.score.toFixed(2)}</span>
          <blockquote>{h.excerpt}</blockquote>
        </li>
      ))}
    </ul>
  );
}

export function ReplyPanel({ ticket, onDone }: { ticket: TicketDetail; onDone: () => unknown }) {
  const { api } = useApp();
  const result = useLoad(() => Promise.all([api.suggestions(ticket.id), api.ticketKnowledge(ticket.id)]), [api, ticket.id, ticket.updated_at]);
  const refresh = async () => { await result.reload(); await onDone(); };
  const action = useAction(refresh);
  return (
    <>
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
      <Loaded result={result} what="reply assistant">
        {([suggestions, hits]) => (
          <div className="grid-2">
            <Card title="AI-suggested replies (drafts)" actions={<button type="button" className="btn btn-primary" disabled={action.busy || ticket.status === "closed"} onClick={() => void action.run(() => api.createSuggestion(ticket.id), "New draft created. Nothing has been sent.")}>Generate suggestion</button>}>
              <p className="hint">Nothing is ever sent automatically. A draft must be submitted, approved, then explicitly sent.</p>
              {ticket.status === "closed" && <p className="hint">Reopen the ticket to draft a reply.</p>}
              {suggestions.length === 0 ? <Empty>No suggestions yet.</Empty> : suggestions.map((s) => <Draft key={s.id} suggestion={s} onDone={refresh} />)}
            </Card>
            <Card title="Retrieved from knowledge base">
              <p className="hint">Source material found for this ticket. These are not replies.</p>
              <HitList hits={hits} />
            </Card>
          </div>
        )}
      </Loaded>
    </>
  );
}

const STATE_TEXT: Record<Suggestion["status"], string> = {
  draft: "Draft: not sent", submitted: "Awaiting approval or sending: not sent", sent: "Sent (simulated delivery)",
  discarded: "Discarded: not sent", superseded: "Superseded: not sent",
};

function Draft({ suggestion: s, onDone }: { suggestion: Suggestion; onDone: () => unknown }) {
  const { api } = useApp();
  const [body, setBody] = useState(s.body);
  useEffect(() => setBody(s.body), [s.body, s.updated_at]);
  const action = useAction(onDone);
  const editable = s.status === "draft";
  const dirty = body !== s.body;
  const save = () => api.editSuggestion(s.id, body);
  return (
    <article className={`draft ${editable ? "" : "inactive"}`}>
      <div className="row"><Badge value={s.status} text={STATE_TEXT[s.status]} /> <ProviderTag provider={s.provider} /></div>
      <small className="muted">Created {dateTime(s.created_at)}{s.edited_by && ` · edited by ${s.edited_by}`}</small>
      {s.warnings.length > 0 && <div className="alert alert-warn" role="alert"><strong>Check before submitting</strong><ul>{s.warnings.map((w) => <li key={w}>{w}</li>)}</ul></div>}
      <Field label={`Reply text (suggestion #${s.id})`}>{(f) => <textarea id={f} rows={editable ? 12 : 5} maxLength={5000} readOnly={!editable} value={body} onChange={(e) => setBody(e.target.value)} />}</Field>
      {s.sources.length > 0 && <small className="muted">Drafted using: {s.sources.map((x) => x.title).join("; ")}</small>}
      {editable && (
        <div className="row">
          <button type="button" className="btn" disabled={action.busy || !dirty || !body.trim()} onClick={() => void action.run(save, "Draft saved. Not sent.")}>Save draft</button>
          <button type="button" className="btn btn-primary" disabled={action.busy || dirty} onClick={() => void action.run(() => api.submitSuggestion(s.id), "Submitted for approval. Not sent.")}>Submit for approval</button>
          <button type="button" className="btn btn-danger" disabled={action.busy} onClick={() => void action.run(() => api.discardSuggestion(s.id), "Draft discarded.")}>Discard</button>
          {dirty && <small className="hint">Unsaved changes: save before submitting.</small>}
        </div>
      )}
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
    </article>
  );
}

export function ActionsPanel({ ticket, onDone }: { ticket: TicketDetail; onDone: () => unknown }) {
  const { api, meta } = useApp();
  const result = useLoad(() => api.approvals({ ticket_id: ticket.id }), [api, ticket.id, ticket.updated_at]);
  const refresh = async () => { await result.reload(); await onDone(); };
  const action = useAction(refresh);
  const [kind, setKind] = useState<ApprovalKind>("refund");
  const [values, setValues] = useState<FormValues>({});
  const [problems, setProblems] = useState<string[]>([]);
  const submit = () => {
    const built = buildPayload(kind, values, false);
    setProblems(built.errors);
    if (!built.errors.length) void action.run(() => api.requestApproval(ticket.id, kind, built.payload), "Action submitted for approval. Nothing has been executed.").then((ok) => ok && setValues({}));
  };
  return (
    <>
      <Card title="Propose an action">
        <p className="hint">Refunds, cancellations and account changes need a supervisor or admin other than the requester.</p>
        <form noValidate onSubmit={(e) => { e.preventDefault(); submit(); }}>
          <Select label="Action type" value={kind} onChange={(v) => { setKind(v as ApprovalKind); setValues({}); setProblems([]); }} options={meta.approval_kinds.filter((k) => k !== "send_reply")} />
          <PayloadFields kind={kind} values={values} onChange={setValues} />
          {problems.length > 0 && <div className="alert alert-error" role="alert"><ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul></div>}
          <ErrorNote error={action.error} />
          <Notice>{action.notice}</Notice>
          <button type="submit" className="btn btn-primary" disabled={action.busy || ticket.status === "closed"}>Submit {label(kind).toLowerCase()} for approval</button>
        </form>
      </Card>
      <h3>Approvals for this ticket</h3>
      <Loaded result={result} what="approvals">
        {(rows) => rows.length === 0 ? <Empty>No approvals for this ticket.</Empty> : <>{rows.map((a) => <ApprovalCard key={a.id} approval={a} onChanged={refresh} />)}</>}
      </Loaded>
    </>
  );
}
