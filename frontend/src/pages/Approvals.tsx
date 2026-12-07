import { useState } from "react";
import { ApprovalCard } from "../components/ApprovalCard";
import { AuditList } from "../components/AuditList";
import { Card, Empty, Loaded, PageHeader, Select } from "../components/ui";
import { useApp } from "../lib/context";
import { useLoad } from "../lib/hooks";

const STATUSES = ["pending", "approved", "executing", "executed", "rejected", "failed", "superseded"];

export function Approvals() {
  const { api } = useApp();
  const [status, setStatus] = useState("pending");
  const result = useLoad(() => Promise.all([api.approvals({ status }), api.audit({ limit: 200 })]), [api, status]);
  return (
    <>
      <PageHeader title="Approval Center" subtitle="Nothing sensitive happens without an approval and a separate, explicit execution step." actions={<button type="button" className="btn" onClick={() => void result.reload()}>Refresh</button>} />
      <div className="filters"><Select label="Status" empty="All (history)" value={status} onChange={setStatus} options={STATUSES} /></div>
      <Loaded result={result} what="approvals">
        {([rows, audit]) => (
          <>
            {rows.length === 0 ? <Empty>No approvals with this status.</Empty> : rows.map((a) => <ApprovalCard key={a.id} approval={a} onChanged={result.reload} />)}
            <Card title="Recent approval audit trail">
              <AuditList entries={audit.filter((e) => e.entity_type === "approval").slice(0, 25)} />
              <p className="hint">Drawn from the latest 200 audit entries.</p>
            </Card>
          </>
        )}
      </Loaded>
    </>
  );
}
