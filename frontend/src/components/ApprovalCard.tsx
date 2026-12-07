import { useEffect, useState } from "react";
import type { Approval } from "../api/types";
import { dateTime, label } from "../lib/format";
import { approveBlock, buildPayload, executeBlock, isSensitive, PAYLOAD_FIELDS, rejectBlock, toForm, type FormValues } from "../lib/rules";
import { useApp } from "../lib/context";
import { useAction, useLoad } from "../lib/hooks";
import { AuditList } from "./AuditList";
import { Badge, ErrorNote, Field, Loaded, Notice } from "./ui";

export function PayloadFields({ kind, values, onChange, disabled }: {
  kind: Approval["kind"]; values: FormValues; onChange: (v: FormValues) => void; disabled?: boolean;
}) {
  return (
    <div className="grid-fields">
      {PAYLOAD_FIELDS[kind].map((f) => (
        <Field key={f.key} label={`${f.label}${f.required ? " (needed to approve)" : ""}`}>
          {(id) => f.type === "long"
            ? <textarea id={id} rows={8} maxLength={f.max} disabled={disabled} value={values[f.key] ?? ""} onChange={(e) => onChange({ ...values, [f.key]: e.target.value })} />
            : <input id={id} inputMode={f.type === "number" ? "decimal" : undefined} maxLength={f.max} disabled={disabled} value={values[f.key] ?? ""} onChange={(e) => onChange({ ...values, [f.key]: e.target.value })} />}
        </Field>
      ))}
    </div>
  );
}

export function ApprovalCard({ approval, onChanged }: { approval: Approval; onChanged: () => unknown }) {
  const { api, agent } = useApp();
  const [values, setValues] = useState(() => toForm(approval.payload));
  const [note, setNote] = useState("");
  const [completion, setCompletion] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [history, setHistory] = useState(false);
  const [problems, setProblems] = useState<string[]>([]);
  const saved = JSON.stringify(approval.payload);
  useEffect(() => { setValues(toForm(approval.payload)); setConfirming(false); }, [saved, approval.status]);
  const action = useAction(onChanged);
  const pending = approval.status === "pending";
  const blocked = approveBlock(agent, approval);
  const noReject = rejectBlock(agent, approval);
  const reply = approval.kind === "send_reply";
  const dirty = JSON.stringify(buildPayload(approval.kind, values, false).payload) !== JSON.stringify(buildPayload(approval.kind, toForm(approval.payload), false).payload);
  const modified = JSON.stringify(approval.payload) !== JSON.stringify(approval.original_payload);

  const check = (complete: boolean) => {
    const result = buildPayload(approval.kind, values, complete);
    setProblems(result.errors);
    return result.errors.length ? null : result.payload;
  };
  const save = () => {
    const payload = check(false);
    if (payload) void action.run(() => api.modifyApproval(approval.id, payload), "Changes saved. Still pending.");
  };
  const approve = () => {
    const payload = check(true);
    if (payload) void action.run(() => api.approve(approval.id, note.trim(), dirty ? payload : undefined), "Approved. Nothing has been executed yet.");
  };
  const execute = () => {
    if (!reply && !completion.trim()) return setProblems(["Say where the action was completed."]);
    setProblems([]);
    void action.run(() => api.execute(approval.id, completion.trim()), reply ? "Reply passed to the channel adapter." : "Completion recorded.").then(() => setConfirming(false));
  };

  return (
    <article className="card approval" data-approval={approval.id}>
      <header className="card-head">
        <h3>#{approval.id} {label(approval.kind)} · <a href={`#/inbox/${approval.ticket_id}`}>Ticket {approval.ticket_id}</a></h3>
        <span className="row">
          {isSensitive(approval.kind) && <Badge tone="serious" text="Supervisor approval required" />}
          <Badge value={approval.status} />
        </span>
      </header>
      <p className="muted">
        Requested by {approval.requested_by} · {dateTime(approval.requested_at)}
        {approval.modified_by && <> · modified by {approval.modified_by}</>}
        {approval.decided_by && <> · {approval.status === "rejected" ? "rejected" : "approved"} by {approval.decided_by} {dateTime(approval.decided_at)}</>}
        {approval.executed_by && <> · executed by {approval.executed_by} {dateTime(approval.executed_at)}</>}
      </p>
      {approval.decision_note && <p>Decision note: {approval.decision_note}</p>}
      <PayloadFields kind={approval.kind} values={values} onChange={setValues} disabled={!pending} />
      {modified && (
        <details><summary>Original proposal</summary><pre>{Object.entries(approval.original_payload).map(([k, v]) => `${label(k)}: ${v}`).join("\n") || "Empty"}</pre></details>
      )}
      {problems.length > 0 && <div className="alert alert-error" role="alert"><ul>{problems.map((p) => <li key={p}>{p}</li>)}</ul></div>}
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
      {pending && (
        <>
          <Field label="Decision note (optional)">{(id) => <input id={id} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />}</Field>
          <div className="row">
            <button type="button" className="btn" disabled={action.busy || !dirty} onClick={save}>Save changes</button>
            <button type="button" className="btn btn-primary" disabled={action.busy || !!blocked} onClick={approve}>{dirty ? "Approve with changes" : "Approve"}</button>
            <button type="button" className="btn btn-danger" disabled={action.busy || !!noReject} onClick={() => void action.run(() => api.reject(approval.id, note.trim()), "Rejected.")}>Reject</button>
          </div>
          {blocked && <p className="hint">{blocked}</p>}
        </>
      )}
      {approval.status === "approved" && (
        <div className="execute">
          <p>{reply ? "Approved, not sent. Sending is a separate step and uses a mock channel: nothing reaches a real customer." : "Approved, not performed. SupportFlow does not carry this out; do it in the relevant system, then record it here."}</p>
          {!reply && <Field label="Completion note (required)">{(id) => <input id={id} maxLength={500} value={completion} onChange={(e) => setCompletion(e.target.value)} />}</Field>}
          {executeBlock(agent, approval)
            ? <p className="hint">{executeBlock(agent, approval)}</p>
            : confirming
              ? <div className="row"><strong>{reply ? "Send this reply (simulated)?" : "Record this as completed?"}</strong><button type="button" className="btn btn-primary" disabled={action.busy} onClick={execute}>Confirm</button><button type="button" className="btn" onClick={() => setConfirming(false)}>Cancel</button></div>
              : <button type="button" className="btn btn-primary" onClick={() => setConfirming(true)}>{reply ? "Send reply (simulated)" : "Mark completed"}</button>}
        </div>
      )}
      <button type="button" className="btn btn-link" aria-expanded={history} onClick={() => setHistory(!history)}>{history ? "Hide" : "Show"} audit history</button>
      {history && <ApprovalHistory approval={approval} />}
    </article>
  );
}

function ApprovalHistory({ approval }: { approval: Approval }) {
  const { api } = useApp();
  const result = useLoad(() => api.audit({ ticket_id: approval.ticket_id, limit: 200 }), [approval.ticket_id, approval.status, approval.modified_by]);
  return (
    <Loaded result={result} what="history">
      {(entries) => <AuditList linkTickets={false} entries={entries.filter((e) => e.entity_type === "approval" && e.entity_id === approval.id)} />}
    </Loaded>
  );
}
