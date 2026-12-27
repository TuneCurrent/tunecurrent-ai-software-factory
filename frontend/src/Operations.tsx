import { useRead } from "./read";
import { Card } from "./components/ui/card";

type OperationsData = {
  pending: number;
  backlog: number;
  broker: number | null;
  active: number;
  completed: number;
  retries: number;
  investigations: number;
  inference: string;
  reservation: string | null;
  cancellation: string | null;
  workers: {
    id: string;
    heartbeat: string;
    observed: boolean;
    workflow: string | null;
  }[];
  events: {
    event: string;
    operation: string;
    message: string;
    phase: string;
    attempts: number;
    eligible: string;
    published: string | null;
    failure: string | null;
  }[];
  deliveries: {
    event: string;
    worker: string;
    epoch: number | null;
    created: string;
    outcome: string;
  }[];
  metrics: {
    wall_seconds: number;
    tokens_per_second: number | null;
    prompt_tokens: number | null;
    output_tokens: number | null;
  } | null;
};
export function Operations({ id }: { id: string }) {
  const { item: o, error } = useRead<OperationsData>(
    "/api/workflows/" + encodeURIComponent(id) + "/operations",
  );
  if (error) return <p>Operations unavailable · {error}</p>;
  if (!o?.workers) return <p>Checking queue and worker observations…</p>;
  return (
    <>
      <Card>
        <div className="rv-row">
          <h3>Queue activity</h3>
          <span className="rv-chip">Redis · {o.broker ?? "Unavailable"}</span>
        </div>
        <dl className="queue-metrics">
          {Object.entries({
            "Pending dispatches": o.pending + " / 64",
            "Outbox backlog": o.backlog,
            "Active deliveries": o.active,
            "Completed deliveries": o.completed,
            "Retry scheduled": o.retries,
            Investigations: o.investigations,
          }).map(([title, value]) => (
            <div key={title}>
              <dt>{title}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        <p>Capacity · 16 active workflows · One delivery per worker</p>
      </Card>
      <Card>
        <h3>Observed workers</h3>
        <p>
          Heartbeats within 15 seconds indicate recent activity. Refresh for a
          new reading.
        </p>
        {!o.workers.some((w) => w.observed) && (
          <p>No recent worker heartbeat</p>
        )}
        {o.workers.map((w) => (
          <div className="worker-reading" key={w.id}>
            <b>Worker {w.id.slice(0, 8)}</b>
            <span>
              {w.observed ? "Recently observed" : "Unavailable"} ·{" "}
              {new Date(w.heartbeat).toLocaleString()}
            </span>
            {w.workflow && <p>Owns {w.workflow}</p>}
          </div>
        ))}
      </Card>
      <Card>
        <h3>Local inference</h3>
        <p>qwen4:latest · Global limit 1 · Waiting count unavailable</p>
        <p>
          Reservation · {o.reservation ?? "None"} · {o.inference}
        </p>
        {o.inference !== "idle" && (
          <p role="alert">
            An unresolved reservation blocks generation. Lease expiry cannot
            establish model availability.
          </p>
        )}
        {o.metrics && (
          <p>
            {o.metrics.wall_seconds.toFixed(3)} s ·{" "}
            {o.metrics.prompt_tokens ?? "Unknown"} input tokens ·{" "}
            {o.metrics.output_tokens ?? "Unknown"} output tokens ·{" "}
            {o.metrics.tokens_per_second?.toFixed(2) ?? "Unknown"} tokens/s
          </p>
        )}
      </Card>
      <Card>
        <h3>Delivery history</h3>
        <p>Cancellation · {o.cancellation ?? "None requested"}</p>
        {o.events.length === 0 && <p>No distributed dispatches</p>}
        {o.events.map((e) => (
          <details key={e.event} className="delivery">
            <summary>
              {e.phase} · {e.attempts} / 3 publications · {e.event.slice(0, 8)}
            </summary>
            <p>Operation · {e.operation}</p>
            <p>Message · {e.message}</p>
            <p>
              Published ·{" "}
              {e.published
                ? new Date(e.published).toLocaleString()
                : "Unconfirmed"}
            </p>
            {e.phase === "retry" && (
              <p>Next eligible · {new Date(e.eligible).toLocaleString()}</p>
            )}
            {e.failure && <p>Failure · {e.failure}</p>}
            {o.deliveries
              .filter((d) => d.event === e.event)
              .map((d, i) => (
                <p key={i}>
                  {new Date(d.created).toLocaleString()} · Worker{" "}
                  {d.worker.slice(0, 8)} · {d.outcome} · Epoch{" "}
                  {d.epoch ?? "None"}
                </p>
              ))}
          </details>
        ))}
      </Card>
    </>
  );
}
