import { Link } from "react-router";
import {
  Check,
  Clock3,
  Minus,
  ShieldCheck,
  AlertTriangle,
  ArrowUpRight,
  GitBranch,
} from "lucide-react";
import { Card } from "./components/ui/card";
import { useRead } from "./read";
import "./workflow.css";

const stages = [
  ["validate_task", "Validate task"],
  ["resolve_plan", "Resolve plan"],
  ["await_plan_review", "Plan review"],
  ["resolve_patch", "Resolve patch"],
  ["await_patch_review", "Patch review"],
  ["await_test_evidence", "Collect test evidence"],
  ["verify_test_evidence", "Verify test evidence"],
  ["resolve_review", "Resolve AI review"],
  ["finalize_advisory_review", "Finalize advisory review"],
];
type Ref = { id: string; digest: string };
type Report = {
  stale: boolean;
  controls: {
    id: string;
    variant: string;
    counts: number[] | null;
    origin: string;
  }[];
  state: {
    task: {
      workflow_id: string;
      job_id: string;
      repository: string;
      number: number;
      mode: string;
      revision: Ref;
    };
    stage: string;
    status: string;
    updated: string;
    error: string | null;
    history: { stage: string; result: string; attempt: number }[];
    review: Ref | null;
    plan: Ref | null;
    patch: Ref | null;
    assessment: string | null;
    original: Ref | null;
    patched: Ref | null;
  };
};
const label = (s: string) => s.replaceAll("_", " ");
export function WorkflowReport() {
  const { item, error } = useRead<Report | null>("/api/workflows/report");
  return (
    <div className="rv wf">
      <p>In-memory workflow state — durable recovery arrives in Day 17.</p>
      {error ? (
        <Card>
          <div role="alert">{error} · Workflow report unavailable</div>
        </Card>
      ) : item === undefined ? (
        <Card>
          <div role="status">Loading workflow report…</div>
        </Card>
      ) : item === null ? (
        <Card>
          Process-local state unavailable. No exported workflow report.
        </Card>
      ) : (
        <Timeline report={item} />
      )}
    </div>
  );
}
function Timeline({ report }: { report: Report }) {
  const s = report.state;
  const waiting = s.status.startsWith("waiting_for");
  const done = s.history.filter(
    (h) => !["missing", "stopped"].includes(h.result),
  ).length;
  const active = stages.find(([id]) => id === s.stage)?.[1];
  return (
    <>
      <Card>
        <div className="rv-row">
          <GitBranch />
          <h2>{s.task.repository}</h2>
          <span className="rv-chip">Revision {s.task.number}</span>
          <span className="rv-chip">
            {s.task.mode === "reuse" ? "Evidence reuse" : "Fresh workflow"}
          </span>
          <span className="ml-auto">Exported report</span>
        </div>
        <div className="rv-row">
          <strong className="wf-title">{label(s.status)}</strong>
          <span>
            · {done} of {stages.length} stages
          </span>
        </div>
        <div className="wf-track" aria-hidden="true">
          {stages.map(([id], i) => (
            <i
              key={id}
              className={
                i < done ? "complete" : id === s.stage ? "current" : ""
              }
            />
          ))}
        </div>
        <div className="rv-row">
          <span>Current stage · {active}</span>
          <span className="ml-auto">
            Exported state as of {new Date(s.updated).toLocaleString()}
          </span>
        </div>
        <p>
          CLI snapshot only. Process-local state unavailable in this dashboard.
          Resume requires the original CLI process.
        </p>
      </Card>
      {(report.stale || s.status === "stale") && (
        <div role="alert">
          Stale revision or evidence. Revalidate before continuing.
        </div>
      )}
      {waiting && (
        <div className="rv-gate">
          <Clock3 />
          {s.stage === "await_test_evidence"
            ? "Waiting for independently authorized test evidence"
            : s.status.includes("investigation")
              ? "Operator investigation required"
              : "Waiting for human review"}
        </div>
      )}
      {s.error && <div role="alert">{label(s.error)}</div>}
      <div className="rv-layout">
        <Card>
          <h2>Stage timeline</h2>
          <ol>
            {stages.map(([id, title], index) => {
              const step = s.history.find((x) => x.stage === id);
              const here = s.stage === id;
              const outcome =
                step?.result ?? (here && waiting ? "waiting" : "pending");
              const Icon =
                outcome === "stopped"
                  ? AlertTriangle
                  : outcome === "absent"
                    ? Minus
                    : outcome === "waiting" || outcome === "missing"
                      ? Clock3
                      : step
                        ? Check
                        : null;
              return (
                <li
                  className="wf-step"
                  key={id}
                  aria-current={here ? "step" : undefined}
                >
                  <div
                    className={
                      "wf-dot " +
                      (step && outcome !== "stopped"
                        ? "complete"
                        : here
                          ? "current"
                          : "")
                    }
                  >
                    {Icon ? <Icon /> : index + 1}
                  </div>
                  <b>{title}</b>
                  <span className={here ? "rv-chip" : ""}>
                    {outcome === "absent" ? "No compatible plan" : outcome}
                  </span>
                </li>
              );
            })}
          </ol>
        </Card>
        <div className="grid min-w-0 gap-4">
          <Card>
            <h2>Stage artifacts</h2>
            {Object.entries({
              "Workflow / thread": s.task.workflow_id,
              Task: s.task.job_id,
              Revision: s.task.revision.id,
              Plan: s.plan?.id,
              Proposal: s.patch?.id,
              Review: s.review?.id,
            }).map(([key, value]) => (
              <div key={key}>
                <span>{key}</span>
                <code className="block">{value ?? "—"}</code>
              </div>
            ))}
            {s.review && (
              <Link className="rv-row" to={"/reviews/" + s.review.id}>
                Open advisory review <ArrowUpRight />
              </Link>
            )}
          </Card>
          <Card>
            <h2>Verified test evidence</h2>
            {!report.controls.length && <p>No verified evidence attached</p>}
            {report.controls.map((c) => (
              <div key={c.id}>
                <strong className="capitalize">{c.variant}</strong> · {c.origin}
                <p>
                  {c.counts
                    ? c.counts[0] +
                      " passed · " +
                      c.counts[1] +
                      " failed · " +
                      c.counts[2] +
                      " skipped"
                    : "Counts unavailable"}
                </p>
                <code>{c.id}</code>
              </div>
            ))}
            {s.assessment && <b>Advisory · {label(s.assessment)}</b>}
          </Card>
        </div>
      </div>
      <div className="rv-gate">
        <ShieldCheck />
        <b>Human review required</b>Execution, merge and deployment are not
        authorized.
      </div>
    </>
  );
}
