import type { Duration } from "../api/types";
import { BarList, Card, Empty, Loaded, PageHeader, Stat } from "../components/ui";
import { useApp } from "../lib/context";
import { hours, label } from "../lib/format";
import { useLoad } from "../lib/hooks";

function Timing({ title, data }: { title: string; data: Duration }) {
  return (
    <Card title={title}>
      {data.count === 0 ? <Empty>No tickets have reached this point yet, so there is nothing to measure.</Empty> : (
        <dl className="kv">
          <div><dt>Tickets measured</dt><dd>{data.count}</dd></div>
          <div><dt>Average</dt><dd>{hours(data.average_hours)}</dd></div>
          <div><dt>Median</dt><dd>{hours(data.median_hours)}</dd></div>
          <div><dt>Range</dt><dd>{hours(data.min_hours)} – {hours(data.max_hours)}</dd></div>
        </dl>
      )}
    </Card>
  );
}

export function AnalyticsPage() {
  const { api } = useApp();
  const result = useLoad(() => api.analytics(), [api]);
  return (
    <>
      <PageHeader title="Analytics" subtitle="Calculated by the API from stored tickets. Demo data is synthetic." actions={<button type="button" className="btn" onClick={() => void result.reload()}>Refresh</button>} />
      <Loaded result={result} what="analytics">
        {(a) => (
          <>
            <div className="stats">
              <Stat title="Escalated tickets" value={a.automation.escalated_tickets} />
              <Stat title="Active needing a person" value={a.automation.needs_human} />
              <Stat title="Unassigned active" value={a.workload.unassigned_to_agent} />
              <Stat title="Suggestions" value={a.suggestions.total} note={`${a.suggestions.edited} edited · ${a.suggestions.sent} sent (mock)`} />
            </div>
            <div className="grid-2">
              <BarList title="Ticket categories" data={a.category} />
              <BarList title="Priorities" data={a.priority} />
              <BarList title="Status distribution" data={a.status} />
              <BarList title="Sentiment" data={a.sentiment} />
              <BarList title="Active tickets by team" data={a.workload.teams} />
              <Card title="Agent workload">
                <div className="table-wrap"><table>
                  <thead><tr><th scope="col">Agent</th><th scope="col">Team</th><th scope="col" className="num">Active tickets</th></tr></thead>
                  <tbody>{a.workload.agents.map((x) => <tr key={x.agent_id}><th scope="row">{x.name}</th><td>{label(x.team)}</td><td className="num">{x.active_tickets}</td></tr>)}</tbody>
                </table></div>
              </Card>
              <Timing title="Resolution time" data={a.resolution_time} />
              <Timing title="First response time" data={a.first_response_time} />
              <BarList title="Rules fired" data={a.automation.rules_fired} />
              <BarList title="Automation actions" data={a.automation.actions} />
              <BarList title="Approvals by status" data={a.approvals} />
            </div>
          </>
        )}
      </Loaded>
    </>
  );
}
