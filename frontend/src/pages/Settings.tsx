import { useState } from "react";
import type { Meta, Role } from "../api/types";
import { Badge, Card, ErrorNote, Field, Loaded, Notice, PageHeader, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { isMockProvider, label } from "../lib/format";
import { useAction, useLoad } from "../lib/hooks";
import { hasRole, validateEmail } from "../lib/rules";

export function integrations(meta: Meta, mode: "api" | "demo") {
  const mock = isMockProvider(meta.ai_provider);
  return [
    { name: "API server", state: mode === "demo" ? "Not connected (demo snapshot)" : "Connected", note: "Verified in Phase 2 with the Starlette adapter. The FastAPI adapter is unverified." },
    { name: "Ticket analysis", state: "Deterministic mock", note: "Local keyword rules with heuristic confidence. Not a trained model." },
    { name: "Reply drafting", state: mock ? "Deterministic mock" : `External: ${meta.ai_provider}`, note: mock ? "Templates plus knowledge-base excerpts. External AI has never been exercised against a real service." : "External provider configured on the server. This integration is unverified." },
    ...Object.entries(meta.channels_simulated).map(([channel, simulated]) => ({ name: `${label(channel)} channel`, state: simulated ? "Mock only" : "Configured", note: simulated ? "Nothing is delivered to anyone." : "Unverified." })),
    { name: "Refund / account systems", state: "Unavailable", note: "No integration. A person performs the action and records it." },
    { name: "PostgreSQL via SQLAlchemy / Alembic", state: "Unverified", note: "The API does not report its database. Verification used the standard-library SQLite repository." },
  ];
}

export function SettingsPage({ apiUrl }: { apiUrl: string }) {
  const { api, agent, meta } = useApp();
  const agents = useLoad(() => api.agents(), [api]);
  const action = useAction(agents.reload);
  const admin = hasRole(agent, "admin");
  const [v, setV] = useState({ name: "", email: "", password: "", role: "agent", team: "general_support" });
  const problem = !v.name.trim() ? "Name is required." : validateEmail(v.email) ?? (v.password.length < 10 ? "Password needs at least 10 characters." : null);
  const create = () => void action.run(() => api.createAgent({ ...v, role: v.role as Role }), "Agent created.").then((ok) => ok && setV({ name: "", email: "", password: "", role: "agent", team: "general_support" }));
  return (
    <>
      <PageHeader title="Settings" />
      <div className="grid-2">
        <Card title="Signed in as">
          <dl className="kv">
            <div><dt>Name</dt><dd>{agent.name}</dd></div><div><dt>Email</dt><dd>{agent.email}</dd></div>
            <div><dt>Role</dt><dd>{label(agent.role)}</dd></div><div><dt>Team</dt><dd>{label(agent.team)}</dd></div>
            <div><dt>API address</dt><dd>{api.mode === "demo" ? "None (demo)" : apiUrl}</dd></div>
          </dl>
        </Card>
        <Card title="Roles">
          <ul>
            <li><strong>Agent</strong>: works tickets, drafts replies, approves replies, requests actions, edits draft articles.</li>
            <li><strong>Supervisor</strong>: also approves and records sensitive actions, manages rules, publishes articles, clears escalation.</li>
            <li><strong>Admin</strong>: also creates and deactivates agents.</li>
          </ul>
        </Card>
      </div>
      <Card title="Integration availability">
        <div className="table-wrap"><table>
          <thead><tr><th scope="col">Service</th><th scope="col">State</th><th scope="col">Notes</th></tr></thead>
          <tbody>{integrations(meta, api.mode).map((i) => <tr key={i.name}><th scope="row">{i.name}</th><td><Badge tone={i.state === "Connected" ? "good" : "warning"} text={i.state} /></td><td>{i.note}</td></tr>)}</tbody>
        </table></div>
        <p className="hint">Secrets and API keys stay on the server and are never sent to this app.</p>
      </Card>
      <Card title="Agents">
        <ErrorNote error={action.error} />
        <Notice>{action.notice}</Notice>
        <Loaded result={agents} what="agents">
          {(rows) => <div className="table-wrap"><table>
            <thead><tr><th scope="col">Name</th><th scope="col">Email</th><th scope="col">Role</th><th scope="col">Team</th><th scope="col">State</th></tr></thead>
            <tbody>{rows.map((r) => <tr key={r.id}><th scope="row">{r.name}</th><td>{r.email}</td><td>{label(r.role)}</td><td>{label(r.team)}</td><td>
              <Badge tone={r.active ? "good" : "neutral"} text={r.active ? "Active" : "Inactive"} />{" "}
              {admin && r.id !== agent.id && <button type="button" className="btn" disabled={action.busy} onClick={() => void action.run(() => api.setAgentActive(r.id, !r.active), "Agent updated.")}>{r.active ? "Deactivate" : "Activate"}</button>}
            </td></tr>)}</tbody>
          </table></div>}
        </Loaded>
        {admin ? (
          <form noValidate onSubmit={(e) => { e.preventDefault(); if (!problem) create(); }}>
            <h3>Add agent</h3>
            <div className="grid-fields">
              <Field label="Name">{(f) => <input id={f} maxLength={100} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />}</Field>
              <Field label="Email">{(f) => <input id={f} type="email" maxLength={254} value={v.email} onChange={(e) => setV({ ...v, email: e.target.value })} />}</Field>
              <Field label="Initial password">{(f) => <input id={f} type="password" autoComplete="new-password" maxLength={200} value={v.password} onChange={(e) => setV({ ...v, password: e.target.value })} />}</Field>
              <Select label="Role" value={v.role} onChange={(role) => setV({ ...v, role })} options={["agent", "supervisor", "admin"]} />
              <Select label="Team" value={v.team} onChange={(team) => setV({ ...v, team })} options={meta.teams} />
            </div>
            {problem && v.name && <p className="hint">{problem}</p>}
            <button type="submit" className="btn btn-primary" disabled={action.busy || !!problem}>Create agent</button>
          </form>
        ) : <p className="hint">Only admins can add or deactivate agents. Password changes are not supported by the API.</p>}
      </Card>
    </>
  );
}
