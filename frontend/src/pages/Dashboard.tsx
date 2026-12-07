import { AuditList } from "../components/AuditList";
import { BarList, Card, Loaded, PageHeader, Stat } from "../components/ui";
import { useApp } from "../lib/context";
import { useLoad } from "../lib/hooks";
import { label } from "../lib/format";

export function Dashboard() {
  const { api, meta } = useApp();
  const result = useLoad(() => Promise.all([api.analytics(), api.audit({ limit: 12 })]), [api]);
  return (
    <>
      <PageHeader title="Dashboard" subtitle="Current support queue" actions={<button type="button" className="btn" onClick={() => void result.reload()}>Refresh</button>} />
      <Loaded result={result} what="dashboard">
        {([a, audit]) => (
          <>
            <div className="stats">
              <Stat title="Total tickets" value={a.volume.total} note={`${a.volume.active} active`} href="#/inbox" />
              {Object.keys(meta.statuses).map((s) => <Stat key={s} title={meta.statuses[s as keyof typeof meta.statuses]} value={a.status[s] ?? 0} />)}
              <Stat title="Escalated tickets" value={a.automation.escalated_tickets} />
              <Stat title="Pending approvals" value={a.approvals.pending} href="#/approvals" />
              <Stat title="Need a person" value={a.automation.needs_human} note="active tickets" />
            </div>
            <div className="grid-2">
              <BarList title="Ticket volume by day (UTC)" data={a.volume.by_day} />
              <BarList title="Volume by channel" data={a.volume.by_channel} />
              <BarList title="Priority" data={a.priority} />
              <BarList title="Category" data={a.category} />
              <Card title="Automation">
                <dl className="kv">
                  {Object.entries(a.automation.actions).map(([k, v]) => <div key={k}><dt>{label(k)}</dt><dd>{v}</dd></div>)}
                  <div><dt>Reply suggestions</dt><dd>{a.suggestions.total} ({a.suggestions.edited} edited, {a.suggestions.sent} sent via mock)</dd></div>
                </dl>
              </Card>
              <Card title="Recent activity"><AuditList entries={audit} /></Card>
            </div>
          </>
        )}
      </Loaded>
    </>
  );
}
