import { Operations } from "./Operations";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { Database, ShieldCheck } from "lucide-react";
import { Ledger } from "./Ledger";
import { useRead, useLive } from "./read";
import { Card } from "./components/ui/card";
import "./workflow.css";

type Detail = {
  task: {
    base_sha: string;
    repository: string;
    number: number;
    revision: { id: string };
  };
  lease: string;
  epoch: number;
  heartbeat: string;
  expires: string;
  status: string;
  latest: string | null;
  previous: string | null;
  stale: boolean;
  operation: string | null;
  artifact: string | null;
  phase: string | null;
  summary: {
    interrupt: string | null;
    state: {
      stage: string;
      review: { id: string } | null;
      error: string | null;
    };
  } | null;
  recovery_required: boolean;
  results: [string, number[] | null][];
  timeline: {
    kind: string;
    epoch: number;
    created: string;
    reference: string | null;
  }[];
};
const label = (value: string) => value.replaceAll("_", " ");
export function DurableWorkflows() {
  const [offset, setOffset] = useState(0);
  const [selected, select] = useState("");
  const { item: ids, error } = useRead<string[]>(
    "/api/workflows?limit=10&offset=" + offset,
  );
  if (error) return <p role="alert">{error}</p>;
  if (!ids) return <p role="status">Loading durable workflows…</p>;
  const id = ids.includes(selected) ? selected : ids[0];
  return (
    <div className="rv wf durable">
      <div className="rv-row">
        <h2>Durable workflows</h2>
        {offset > 0 && (
          <button onClick={() => setOffset(offset - 10)}>Newer</button>
        )}
        {ids.length === 10 && (
          <button onClick={() => setOffset(offset + 10)}>Older</button>
        )}
      </div>
      {id ? (
        <>
          <label>
            Workflow{" "}
            <select value={id} onChange={(e) => select(e.target.value)}>
              {ids.map((w) => (
                <option key={w}>{w}</option>
              ))}
            </select>
          </label>
          <p>
            <Link to={"/workflows/" + id}>Open timeline</Link>
          </p>
          <Workflow key={id} id={id} />
        </>
      ) : (
        <p>No durable workflows on this page.</p>
      )}
    </div>
  );
}
function Workflow({ id }: { id: string }) {
  const {
    item: d,
    error,
    stale,
  } = useLive<Detail>("/api/workflows/" + encodeURIComponent(id));
  if (error) return <p role="alert">{error}</p>;
  if (!d) return <p role="status">Checking persisted checkpoints…</p>;
  const s = d.summary?.state;
  const recovered = d.timeline.filter((e) => e.kind === "recovery").length;
  const uncertain =
    d.phase === "ambiguous" ||
    (d.phase === "dispatched" && d.lease !== "active");
  return (
    <>
      <Card>
        <div className="rv-row">
          <Database />
          <h2>{d.task.repository}</h2>
          <span className="rv-chip">Revision {d.task.number}</span>
        </div>
        {stale && <p role="alert">Stale data · last successful observation</p>}
        <p>
          Source {d.task.base_sha} · Task {d.task.revision.id}
        </p>
        {d.status.startsWith("waiting") && (
          <p>Operator review required on the trusted host.</p>
        )}
        <h3 className="wf-title">
          {d.recovery_required ? "Recovery required" : label(d.status)}
        </h3>
        {d.stale && <p role="alert">Stale revision · progress blocked</p>}
        {uncertain && (
          <p role="alert">
            Ambiguous inference · investigate before continuing
          </p>
        )}
        {d.recovery_required && <p>Last recorded status · {label(d.status)}</p>}
        <p>
          {s ? label(s.stage) : "Awaiting first checkpoint"}{" "}
          {s?.error && label(s.error)}
        </p>
        <p>Workflow · {id}</p>
        <p>Task revision · {d.task.revision.id}</p>
        <p className="rv-row">
          <ShieldCheck />
          Human review required. Execution, merge and deployment denied.
        </p>
      </Card>
      <div className="rv-layout">
        <Card>
          <h3>Ownership</h3>
          <p>
            Lease {d.lease} · Epoch {d.epoch}
          </p>
          <p>Last heartbeat · {new Date(d.heartbeat).toLocaleString()}</p>
          <p>Lease boundary · {new Date(d.expires).toLocaleString()}</p>
          <p>Point-in-time reading. A lease alone does not prove progress.</p>
        </Card>
        <Card>
          <h3>PostgreSQL checkpoints</h3>
          <p>{d.latest ? "Persisted · " + d.latest : "No checkpoint yet"}</p>
          <p>Previous · {d.previous ?? "None"}</p>
          {d.summary?.interrupt && !d.recovery_required && (
            <p>Pending interrupt · {d.summary.interrupt}</p>
          )}
          <p>Recoveries · {recovered}</p>
        </Card>
      </div>
      {d.operation && (
        <Card>
          <h3>Advisory review</h3>
          <p>Operation · {d.operation}</p>
          {d.artifact && (
            <p>
              {d.timeline.some(
                (e) => e.kind === "reconciled" && e.reference === d.operation,
              )
                ? "Reconciled and reused"
                : "Generated"}{" "}
              · {d.artifact}
            </p>
          )}
          {d.results.map(([variant, n]) => (
            <p key={variant}>
              Reused {variant} evidence ·{" "}
              {n
                ? n[0] + " passed · " + n[1] + " failed · " + n[2] + " skipped"
                : "Unavailable"}
            </p>
          ))}
          {s?.review && (
            <Link to={"/reviews/" + encodeURIComponent(s.review.id)}>
              Open advisory review
            </Link>
          )}
        </Card>
      )}
      <Operations id={id} />
      <Card>
        <h3>Durable timeline</h3>
        <ol>
          {d.timeline.map((e, i) => (
            <li key={i}>
              <strong>{label(e.kind)}</strong> · Epoch {e.epoch} ·{" "}
              {new Date(e.created).toLocaleString()}
              {e.reference && <div>{e.reference}</div>}
            </li>
          ))}
        </ol>
      </Card>
    </>
  );
}

export function RunTimeline() {
  const { id = "" } = useParams();
  if (!/^[a-f0-9-]{36}$/.test(id)) return <p>Invalid workflow</p>;
  return (
    <div className="rv wf durable">
      <h1>Workflow timeline</h1>
      <Workflow id={id} key={id} />
      <Ledger key={"events" + id} page={"timeline/" + id} />
    </div>
  );
}
