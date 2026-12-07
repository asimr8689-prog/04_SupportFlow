import { useState } from "react";
import type { Rule, RuleActions, RuleConditions } from "../api/types";
import { Badge, Card, Empty, ErrorNote, Field, Loaded, Notice, PageHeader, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { describeActions, describeConditions, hasRole, splitList } from "../lib/rules";

export function Rules() {
  const { api, agent } = useApp();
  const result = useLoad(() => api.rules(), [api]);
  const action = useAction(result.reload);
  const [editing, setEditing] = useState<Rule | "new" | null>(null);
  const manage = hasRole(agent, "supervisor");
  return (
    <>
      <PageHeader title="Automation Rules" subtitle="Rules route, prioritise, escalate and propose. They never approve, send or refund." actions={<button type="button" className="btn btn-primary" disabled={!manage} onClick={() => setEditing("new")}>New rule</button>} />
      {!manage && <p className="hint">Viewing only. Changing rules needs the supervisor role. Rules can be disabled, not deleted.</p>}
      {editing && <RuleForm key={editing === "new" ? "new" : editing.id} rule={editing === "new" ? null : editing} onClose={() => setEditing(null)} onSaved={() => { setEditing(null); void result.reload(); }} />}
      <ErrorNote error={action.error} />
      <Notice>{action.notice}</Notice>
      <Loaded result={result} what="rules">
        {(rules) => rules.length === 0 ? <Empty>No rules configured.</Empty> : (
          <div className="grid-2">
            {rules.map((r) => (
              <Card key={r.id} title={r.name} actions={<Badge tone={r.enabled ? "good" : "neutral"} text={r.enabled ? "Enabled" : "Disabled"} />}>
                <p className="muted">Position {r.position}{r.stop_processing && " · stops further rules"}</p>
                <h3>When all of</h3><ul>{describeConditions(r.conditions).map((c) => <li key={c}>{c}</li>)}</ul>
                <h3>Then</h3><ul>{describeActions(r.actions).map((c) => <li key={c}>{c}</li>)}</ul>
                {manage && <div className="row">
                  <button type="button" className="btn" disabled={action.busy} onClick={() => void action.run(() => api.updateRule(r.id, { enabled: !r.enabled }), `${r.name} ${r.enabled ? "disabled" : "enabled"}.`)}>{r.enabled ? "Disable" : "Enable"}</button>
                  <button type="button" className="btn" onClick={() => setEditing(r)}>Edit</button>
                </div>}
              </Card>
            ))}
          </div>
        )}
      </Loaded>
    </>
  );
}

function RuleForm({ rule, onClose, onSaved }: { rule: Rule | null; onClose: () => void; onSaved: () => void }) {
  const { api, meta } = useApp();
  const c = rule?.conditions ?? {};
  const a = rule?.actions ?? {};
  const [name, setName] = useState(rule?.name ?? "");
  const [position, setPosition] = useState(String(rule?.position ?? 100));
  const [stop, setStop] = useState(rule?.stop_processing ?? false);
  const [lists, setLists] = useState({ category: c.category ?? [], priority: c.priority ?? [], sentiment: c.sentiment ?? [], customer_type: c.customer_type ?? [] });
  const [keywords, setKeywords] = useState(c.keywords_any?.join(", ") ?? "");
  const [intents, setIntents] = useState(c.intents_any?.join(", ") ?? "");
  const [needsHuman, setNeedsHuman] = useState(c.needs_human === undefined ? "" : String(c.needs_human));
  const [team, setTeam] = useState(a.assign_team ?? "");
  const [priority, setPriority] = useState(a.set_priority ?? "");
  const [escalate, setEscalate] = useState(!!a.escalate);
  const [human, setHuman] = useState(!!a.require_human);
  const [propose, setPropose] = useState(a.propose_approval ?? "");
  const action = useAction();
  const conditions: RuleConditions = {};
  for (const [k, v] of Object.entries(lists)) if (v.length) conditions[k as "category"] = v;
  if (splitList(keywords).length) conditions.keywords_any = splitList(keywords);
  if (splitList(intents).length) conditions.intents_any = splitList(intents);
  if (needsHuman) conditions.needs_human = needsHuman === "true";
  const actions: RuleActions = {};
  if (team) actions.assign_team = team;
  if (priority) actions.set_priority = priority;
  if (escalate) actions.escalate = true;
  if (human) actions.require_human = true;
  if (propose) actions.propose_approval = propose;
  const pos = Number(position);
  const problem = !name.trim() ? "Name is required." : !Number.isInteger(pos) || pos < 0 || pos > 10000 ? "Position must be a whole number from 0 to 10000."
    : !Object.keys(conditions).length ? "Add at least one condition." : !Object.keys(actions).length ? "Add at least one action." : null;
  const save = () => void action.run(async () => {
    const body = { name, position: pos, stop_processing: stop, conditions, actions };
    if (rule) await api.updateRule(rule.id, body); else await api.createRule(body);
    onSaved();
  });
  const checks = (key: keyof typeof lists, options: string[]) => (
    <fieldset><legend>{label(key)} (any of)</legend>{options.map((o) => (
      <label key={o} className="check"><input type="checkbox" checked={lists[key].includes(o)} onChange={(e) => setLists({ ...lists, [key]: e.target.checked ? [...lists[key], o] : lists[key].filter((x) => x !== o) })} /> {label(o)}</label>
    ))}</fieldset>
  );
  const box = (text: string, value: boolean, set: (v: boolean) => void) => <label className="check"><input type="checkbox" checked={value} onChange={(e) => set(e.target.checked)} /> {text}</label>;
  return (
    <form className="card" noValidate onSubmit={(e) => { e.preventDefault(); if (!problem) save(); }}>
      <h2>{rule ? `Edit rule: ${rule.name}` : "New rule"}</h2>
      <div className="grid-fields">
        <Field label="Name">{(f) => <input id={f} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />}</Field>
        <Field label="Position (lower runs first)">{(f) => <input id={f} inputMode="numeric" value={position} onChange={(e) => setPosition(e.target.value)} />}</Field>
      </div>
      <h3>Conditions</h3>
      <div className="grid-fields">{checks("category", meta.categories)}{checks("priority", meta.priorities)}{checks("sentiment", meta.sentiments)}{checks("customer_type", meta.customer_types)}</div>
      <div className="grid-fields">
        <Field label="Keywords (comma separated)">{(f) => <input id={f} value={keywords} onChange={(e) => setKeywords(e.target.value)} />}</Field>
        <Field label="Intents (comma separated)">{(f) => <input id={f} value={intents} onChange={(e) => setIntents(e.target.value)} />}</Field>
        <Select label="Needs a person" empty="Any" value={needsHuman} onChange={setNeedsHuman} options={[{ value: "true", label: "Yes" }, { value: "false", label: "No" }]} />
      </div>
      <h3>Actions</h3>
      <div className="grid-fields">
        <Select label="Assign team" empty="No change" value={team} onChange={setTeam} options={meta.teams} />
        <Select label="Raise priority to" empty="No change" value={priority} onChange={setPriority} options={meta.priorities} />
        <Select label="Propose approval" empty="None" value={propose} onChange={setPropose} options={meta.approval_kinds.filter((k) => k !== "send_reply")} />
      </div>
      <div className="row">{box("Escalate", escalate, setEscalate)}{box("Require a person", human, setHuman)}{box("Stop processing further rules", stop, setStop)}</div>
      {problem && <p className="hint">{problem}</p>}
      <ErrorNote error={action.error} />
      <div className="row"><button type="submit" className="btn btn-primary" disabled={action.busy || !!problem}>Save rule</button><button type="button" className="btn" onClick={onClose}>Cancel</button></div>
    </form>
  );
}
