import { useState } from "react";
import type { RulesPreview, TicketDetail } from "../api/types";
import { Badge, Card, Confidence, Empty, ErrorNote, Notice, ProviderTag } from "../components/ui";
import { useApp } from "../lib/context";
import { dateTime, isMockProvider, label } from "../lib/format";
import { useAction } from "../lib/hooks";
import { describeActions } from "../lib/rules";

export function AnalysisPanel({ ticket, onDone }: { ticket: TicketDetail; onDone: () => unknown }) {
  const { api } = useApp();
  const action = useAction(onDone);
  const preview = useAction();
  const [outcome, setOutcome] = useState<RulesPreview | null>(null);
  const analysis = ticket.analysis;
  const rerun = <button type="button" className="btn" disabled={action.busy} onClick={() => void action.run(() => api.analyse(ticket.id), "Re-analysed. Manual team, priority and category edits are kept.")}>Re-analyse</button>;
  if (!analysis) return <Card title="Ticket analysis" actions={rerun}><Empty>No analysis yet.</Empty></Card>;
  const r = analysis.result;
  const entities = Object.entries(r.entities).filter(([, v]) => v.length);
  return (
    <>
      <Card title="Ticket analysis" actions={rerun}>
        <p><ProviderTag provider={analysis.provider} /> <span className="muted">{dateTime(analysis.created_at)}</span></p>
        {isMockProvider(analysis.provider) && <p className="hint">Produced by deterministic keyword rules, not a trained model. Confidence values are heuristic scores, not probabilities.</p>}
        <ErrorNote error={action.error} />
        <Notice>{action.notice}</Notice>
        <h3>Summary</h3>
        <p>{r.summary}</p>
        <div className="table-wrap">
          <table>
            <thead><tr><th scope="col">Classification</th><th scope="col">Value</th><th scope="col">Confidence</th><th scope="col">Reasons</th></tr></thead>
            <tbody>
              {(["category", "urgency", "priority", "sentiment"] as const).map((key) => (
                <tr key={key}><th scope="row">{label(key)}</th><td><Badge value={r[key].value} /></td><td><Confidence value={r[key].confidence} /></td><td>{r[key].reasons.join(" ")}</td></tr>
              ))}
              {r.intents.map((i) => (
                <tr key={i.intent}><th scope="row">Intent</th><td>{label(i.intent)}</td><td><Confidence value={i.confidence} /></td><td>{i.reason}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>Flags</h3>
        <div className="row">
          {Object.entries(r.flags).map(([k, on]) => <Badge key={k} tone={on ? "serious" : "neutral"} text={`${label(k)}: ${on ? "yes" : "no"}`} />)}
        </div>
        {r.risks.length > 0 && <p><strong>Risk indicators:</strong> {r.risks.map(label).join(", ")}</p>}
        <p><strong>Needs a person:</strong> {r.needs_human ? r.human_reasons.join(" ") || "Yes" : "Not flagged by analysis"}</p>
        <h3>Extracted entities and references</h3>
        {entities.length === 0 ? <Empty>No order IDs, products or other references found.</Empty> : (
          <dl className="kv">{entities.map(([k, v]) => <div key={k}><dt>{k === "order_ids" ? "Order IDs" : k === "skus" ? "SKUs" : label(k)}</dt><dd>{v.join(", ")}</dd></div>)}</dl>
        )}
      </Card>
      <Card title="Routing rules preview" actions={<button type="button" className="btn" disabled={preview.busy} onClick={() => void preview.run(async () => setOutcome(await api.rulesPreview(ticket.id)))}>Run dry run</button>}>
        <p className="hint">Shows what the current rules would do. Changes nothing.</p>
        <ErrorNote error={preview.error} />
        {outcome && (outcome.fired.length === 0 ? <Empty>No rules match.</Empty> : (
          <ul>
            {outcome.fired.map((f) => <li key={f.rule_id}><strong>{f.name}</strong>: {f.applied.join(", ") || "matched, no change"}</li>)}
            {outcome.proposals.length > 0 && <li>Would propose: {outcome.proposals.map((p) => describeActions({ propose_approval: p.kind })[0]).join("; ")}</li>}
          </ul>
        ))}
      </Card>
    </>
  );
}
