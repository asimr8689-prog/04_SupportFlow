import type { AuditEntry } from "../api/types";
import { auditDetails, dateTime, label } from "../lib/format";
import { Empty } from "./ui";

export function AuditList({ entries, linkTickets = true }: { entries: AuditEntry[]; linkTickets?: boolean }) {
  if (!entries.length) return <Empty>No audit entries.</Empty>;
  return (
    <ol className="timeline">
      {entries.map((e) => (
        <li key={e.id}>
          <div>
            <strong>{label(e.action)}</strong>
            {linkTickets && e.ticket_id !== null && <> · <a href={`#/inbox/${e.ticket_id}`}>Ticket {e.ticket_id}</a></>}
          </div>
          <div className="muted">{e.actor} ({e.actor_type}) · {dateTime(e.created_at)}</div>
          {Object.keys(e.details).length > 0 && <div className="details">{auditDetails(e.details)}</div>}
        </li>
      ))}
    </ol>
  );
}
