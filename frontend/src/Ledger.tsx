import { useLive } from "./read";
import { useState } from "react";
type Row = Record<string, string>;
function Inspect({ id }: { id: string }) {
  const [result, set] = useState("");
  async function verify() {
    try {
      const r = await fetch("/api/ledger/artifacts/" + id, {
        cache: "no-store",
      });
      set(
        r.ok
          ? JSON.stringify(await r.json(), null, 2)
          : r.status === 412
            ? "Integrity check failed"
            : "Storage unavailable",
      );
    } catch {
      set("Storage unavailable");
    }
  }
  return (
    <>
      <button onClick={verify}>Verify and inspect</button>
      <pre role="status">{result}</pre>
    </>
  );
}
export function Ledger({ page }: { page: string }) {
  const [offset, move] = useState(0);
  const timeline = page.startsWith("timeline/");
  const url = timeline
    ? "/api/workflows/" + page.slice(9) + "/timeline"
    : "/api/ledger/" + page;
  const { item, error, stale } = useLive<Row[]>(url + "?offset=" + offset);
  const rows = Array.isArray(item) ? item : error || item ? null : undefined;
  const headings: Record<string, string> = {
    alerts: "Operational alerts",
    evaluations: "Quality evaluations",
    performance: "Performance history",
    tasks: "Task revisions",
    traces: "Maintenance traces",
  };
  return (
    <section className="ledger">
      {stale && <p role="alert">Stale data · last successful observation</p>}
      {timeline ? (
        <h2>Event history</h2>
      ) : headings[page] ? (
        <h1>{headings[page]}</h1>
      ) : page === "metrics" ? (
        <h2>Integration activity</h2>
      ) : (
        <h1>
          {page === "approvals"
            ? "Release approvals"
            : page === "deployments"
              ? "Deployment history"
              : page === "observability"
                ? "Service health"
                : page === "github"
                  ? "GitHub access"
                  : page === "candidates"
                    ? "Task candidates"
                    : page === "events"
                      ? "Repository observations"
                      : "Verified storage"}
        </h1>
      )}
      {page === "performance" && (
        <p>
          Historical medians ·{" "}
          <a href="/observability">Current worker and queue health</a> ·{" "}
          <a href="/alerts">Resource warnings</a>
        </p>
      )}
      {page === "deployments" && (
        <p>
          Verified records at the time shown. Check live readiness with make
          staging-verify.
        </p>
      )}
      {page === "approvals" && (
        <p>
          Evidence references reflect the requested revision. Only the host
          operator can decide.
        </p>
      )}
      {page === "observability" && location.port === "18080" && (
        <p>
          With monitoring forwards active ·{" "}
          <a href="http://127.0.0.1:13000">Grafana</a> ·{" "}
          <a href="http://127.0.0.1:16686">Jaeger</a>
        </p>
      )}
      {page === "github" && (
        <p>
          Personal access token · Operator rotation required · Expiry unknown.
          Intended read-only scope. Successful checks cover account, repository,
          commit, issues and pull requests. Reads cannot prove full permissions
          or grant execution.
        </p>
      )}
      {page === "candidates" && (
        <p>
          Untrusted source content · Human review required before conversion.
          Execution is disabled.
        </p>
      )}
      {!rows ? (
        <p role="status">
          {rows === null ? "Database unavailable" : "Loading…"}
        </p>
      ) : !rows.length ? (
        <p>No records</p>
      ) : (
        rows.map((row, i) => (
          <article key={i}>
            <dl>
              {Object.entries(row).map(([k, v]) => (
                <div key={k}>
                  <dt>{k.replaceAll("_", " ")}</dt>
                  <dd>{v}</dd>
                </div>
              ))}
            </dl>
            {row.trace &&
              /^[0-9a-f]{32}$/.test(row.trace) &&
              location.port === "18080" && (
                <p>
                  <a href={"http://127.0.0.1:16686/trace/" + row.trace}>
                    Inspect trace
                  </a>
                </p>
              )}
            {page === "artifacts" && row.reference && (
              <Inspect id={row.reference} />
            )}
          </article>
        ))
      )}
      {offset > 0 && (
        <button onClick={() => move(offset - 25)}>Previous</button>
      )}
      {rows?.length === 25 && (
        <button onClick={() => move(offset + 25)}>Next</button>
      )}
    </section>
  );
}
