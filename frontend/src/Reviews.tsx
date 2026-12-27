import { useEffect, useState } from "react";
import { Link, useParams } from "react-router";
import {
  ArrowLeft,
  ArrowUpRight,
  Copy,
  FileCode2,
  GitBranch,
  ShieldCheck,
  FlaskConical,
  ScanSearch,
  LockKeyhole,
  ChevronRight,
} from "lucide-react";
import { Card } from "./components/ui/card";
import "./reviews.css";

type Control = {
  id: string;
  variant: string;
  origin: string;
  expected: boolean;
  counts: number[] | null;
  seconds: number;
  result: {
    status: string;
    cleanup: string;
    code: number | null;
    verified: boolean;
  };
};
type Finding = {
  topic: string;
  category: string;
  severity: string;
  line: number;
  path: string;
  reference: string;
};
type Summary = {
  id: string;
  repository: string;
  assessment: string;
  origin: string;
  state: string;
  created: string;
  findings: number;
};
type Detail = {
  state: string;
  checksum: string;
  descriptions: Record<string, string[]>;
  review: {
    id: string;
    created: string;
    model: string;
    model_digest: string | null;
    origin: string;
    evidence_digest: string;
    metrics: Record<string, number | null>;
    facts: {
      proposal_id: string;
      proposal_digest: string;
      revision: string;
      number: number;
      task_digest: string;
      base: string;
      repository: string;
      snapshot: string;
      criteria: string[];
      objective: string;
      files: { path: string; original: string; proposed: string }[];
      diff_hash: string;
      added: number;
      removed: number;
      controls: Control[];
      definition: string;
      policy: string;
      limits: Record<string, number>;
      limitation: string;
    };
    opinion: {
      assessment: string;
      summary: string;
      findings: Finding[];
      arithmetic: string;
      signature: string;
      scope: string;
      test_support: string;
      limitation: string;
    };
  };
};

const words = (s: string) => s.replaceAll("_", " ");
const date = (s: string) => new Date(s).toLocaleString();
const safe = (s: string) =>
  s.replace(/[\p{Cf}\p{Cc}]/gu, (c) => (c === "\n" || c === "\t" ? c : "�"));
async function read<T>(url: string, signal: AbortSignal): Promise<T> {
  const res = await fetch(url, {
    signal,
    cache: "no-store",
    redirect: "error",
  });
  if (!res.ok)
    throw Error(
      (
        {
          503: "Database unavailable",
          409: "Integrity verification failed",
          404: "Review not found",
          412: "Source provenance unavailable",
        } as Record<number, string>
      )[res.status] ?? "Review unavailable",
    );
  const reader = res.body?.getReader();
  if (!reader) throw Error();
  const decoder = new TextDecoder("utf-8", { fatal: true });
  let raw = "",
    size = 0;
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    size += value.length;
    if (size > 98304) {
      await reader.cancel();
      throw Error();
    }
    raw += decoder.decode(value, { stream: true });
  }
  return JSON.parse(raw + decoder.decode(), (_, v) =>
    typeof v === "string" ? safe(v.slice(0, 32768)) : v,
  );
}
function useRead<T>(url: string) {
  const [data, set] = useState<{ item?: T; error?: string }>({});
  useEffect(() => {
    if (!url) return;
    const c = new AbortController();
    read<T>(url, c.signal)
      .then((item) => {
        if (!c.signal.aborted) set({ item });
      })
      .catch((e) => {
        if (!c.signal.aborted)
          set({
            error: [
              "Database unavailable",
              "Integrity verification failed",
              "Review not found",
              "Source provenance unavailable",
            ].includes(e.message)
              ? e.message
              : "Review unavailable",
          });
      });
    return () => c.abort();
  }, [url]);
  return data;
}
function Loading({ error }: { error?: string }) {
  return (
    <Card>
      <div role={error ? "alert" : "status"}>
        {error ?? "Loading verified evidence…"}
      </div>
    </Card>
  );
}
function List({ page, change }: { page: number; change: (n: number) => void }) {
  const { item, error } = useRead<Summary[]>(
    "/api/reviews?limit=10&offset=" + page * 10,
  );
  return (
    <>
      <h1>Code reviews</h1>
      <p>Persisted advisory reviews · Local workspace</p>
      {!item ? (
        <Loading error={error} />
      ) : !item.length ? (
        <Card>No reviews generated yet.</Card>
      ) : (
        item.slice(0, 10).map((r) => (
          <Link className="rv-link" key={r.id} to={"/reviews/" + r.id}>
            <Card>
              <div className="rv-row">
                <FileCode2 />
                <strong>{r.repository}</strong>
                <span className="rv-chip">
                  {r.origin === "ollama" ? "Local AI" : "Mock"}
                </span>
                <span>{r.state}</span>
                <ArrowUpRight className="ml-auto" />
              </div>
              <div className="rv-row">
                <b>{words(r.assessment)}</b>
                <span>{r.findings} findings</span>
                <time>{date(r.created)}</time>
              </div>
            </Card>
          </Link>
        ))
      )}
      {page > 0 && <button onClick={() => change(page - 1)}>Previous</button>}
      {item?.length === 10 && (
        <button onClick={() => change(page + 1)}>Next</button>
      )}
    </>
  );
}
function Clipboard({ label, value }: { label: string; value: string }) {
  const [status, set] = useState("");
  return (
    <div className="rv-id">
      <span>{label}</span>
      <code>{value}</code>
      <button
        aria-label={"Copy " + label}
        onClick={() =>
          navigator.clipboard.writeText(value).then(
            () => set("Copied"),
            () => set("Unavailable"),
          )
        }
      >
        <Copy />
        <span role="status">{status}</span>
      </button>
    </div>
  );
}
function Code({ diff }: { diff: string }) {
  const [split, toggle] = useState(false);
  const [file, choose] = useState(0);
  const files = diff.split(/^--- a\//m).slice(1, 5);
  const lines = (files[file] ?? "").trimEnd().split("\n").slice(2, 502);
  let old = 0,
    next = 0;
  const rows = lines.flatMap((text) => {
    const h = text.match(/^@@ -(\d+).*?\+(\d+)/);
    if (h) {
      old = +h[1];
      next = +h[2];
      return [];
    }
    if (![" ", "+", "-"].includes(text[0])) return [];
    return [
      {
        text,
        a: text[0] === "+" ? null : old++,
        b: text[0] === "-" ? null : next++,
      },
    ];
  });
  function grid(side: "Original" | "Proposed" | "Unified") {
    return (
      <div
        className="rv-scroll"
        tabIndex={0}
        role="region"
        aria-label={side + " code"}
      >
        <div className="rv-code">
          {split && <b>{side}</b>}
          {rows.map(({ text, a, b }, i) =>
            (side === "Original" && !a) ||
            (side === "Proposed" && !b) ? null : (
              <div key={i} className={!a ? "rv-plus" : !b ? "rv-minus" : ""}>
                {side !== "Proposed" && <span>{a}</span>}
                {side !== "Original" && <span>{b}</span>}
                <code>{text}</code>
              </div>
            ),
          )}
        </div>
      </div>
    );
  }
  return (
    <>
      <div className="rv-row">
        {files.length > 1 && (
          <select
            aria-label="File"
            value={file}
            onChange={(e) => choose(+e.target.value)}
          >
            {files.map((f, i) => (
              <option key={i} value={i}>
                {f.split("\n")[0]}
              </option>
            ))}
          </select>
        )}
        <button aria-pressed={!split} onClick={() => toggle(false)}>
          Unified
        </button>
        <button aria-pressed={split} onClick={() => toggle(true)}>
          Side by side
        </button>
      </div>
      {split ? (
        <div className="rv-pair">
          {grid("Original")}
          {grid("Proposed")}
        </div>
      ) : (
        grid("Unified")
      )}
    </>
  );
}
function Diff({ facts }: { facts: Detail["review"]["facts"] }) {
  const [open, set] = useState(false);
  const { item, error } = useRead<{ diff: string; digest: string }>(
    open ? "/api/patches/" + facts.proposal_id + "/diff" : "",
  );
  return (
    <Card>
      <div className="rv-row">
        <FileCode2 />
        <h2>Patch diff</h2>
        <code>{facts.files[0].path}</code>
        <b className="rv-good ml-auto">+{facts.added}</b>
        <b className="rv-bad">−{facts.removed}</b>
      </div>
      {!open ? (
        <div className="rv-load">
          <span>Source is hidden until requested.</span>
          <button onClick={() => set(true)}>
            Load diff <ChevronRight />
          </button>
        </div>
      ) : !item ? (
        <Loading error={error} />
      ) : item.digest === facts.diff_hash ? (
        <Code diff={item.diff} />
      ) : (
        <div role="alert">Integrity verification failed</div>
      )}
    </Card>
  );
}
function Tests({ facts: f }: { facts: Detail["review"]["facts"] }) {
  return (
    <Card>
      <div className="rv-row">
        <FlaskConical />
        <h2>Test evidence</h2>
        <code className="ml-auto">
          {f.definition} · {f.policy}
        </code>
      </div>
      <div className="rv-tests">
        {["original", "patched"].map((v) => {
          const all = f.controls.filter((c) => c.variant === v);
          return (
            <div key={v}>
              {!all.length && <p>{v} evidence missing</p>}
              {all.map((c) => (
                <div className="rv-run" key={c.id}>
                  <div className="rv-row">
                    <strong>{v === "original" ? "Original" : "Patched"}</strong>
                    <span className="rv-chip">{c.origin}</span>
                  </div>
                  <b className={c.expected ? "rv-good" : "rv-warn"}>
                    {c.expected
                      ? v === "original"
                        ? "Expected negative control"
                        : "Positive control passed"
                      : words(c.result.status)}
                  </b>
                  {c.counts ? (
                    <>
                      <div className="rv-ticks" aria-hidden="true">
                        {Array.from({ length: 5 }, (_, i) => (
                          <i
                            key={i}
                            className={i < c.counts![0] ? "pass" : ""}
                          />
                        ))}
                      </div>
                      <strong>
                        {c.counts[0]} passed · {c.counts[1]} failed ·{" "}
                        {c.counts[2]} skipped
                      </strong>
                    </>
                  ) : (
                    <p>Counts unavailable</p>
                  )}
                  <p>
                    {c.seconds.toFixed(6)} s · Guest exit{" "}
                    {c.result.code ?? "unknown"}
                  </p>
                  <p>
                    Cleanup{" "}
                    {c.result.cleanup === "removed"
                      ? "verified"
                      : words(c.result.cleanup)}{" "}
                    · {c.counts ? "No timeout or OOM" : words(c.result.status)}
                  </p>
                </div>
              ))}
            </div>
          );
        })}
      </div>
      <p>
        Limits · {f.limits.cpu} CPU · {f.limits.memory_mib} MiB RAM ·{" "}
        {f.limits.pids} processes · {f.limits.seconds} s ·{" "}
        {f.limits.scratch_mib} MiB scratch · {f.limits.output_bytes} B output
      </p>
    </Card>
  );
}
function Findings({ data }: { data: Detail }) {
  const { opinion: o, facts: f } = data.review;
  const [severity, filter] = useState(""),
    [category, select] = useState("");
  const shown = o.findings
    .slice(0, 8)
    .filter(
      (x) =>
        (!severity || severity === x.severity) &&
        (!category || category === x.category),
    );
  return (
    <Card>
      <div className="rv-row">
        <ScanSearch />
        <h2>AI findings</h2>
        <span className="rv-chip">Advisory</span>
      </div>
      <strong className="rv-verdict">{words(o.assessment)}</strong>
      <p>{o.summary}</p>
      <div className="rv-row">
        {(["severity", "category"] as const).map((k) => (
          <select
            key={k}
            aria-label={"Filter by " + k}
            onChange={(e) =>
              (k === "severity" ? filter : select)(e.target.value)
            }
          >
            <option value="">
              All {k === "severity" ? "severities" : "categories"}
            </option>
            {[...new Set(o.findings.slice(0, 8).map((x) => x[k]))].map((x) => (
              <option key={x}>{x}</option>
            ))}
          </select>
        ))}
      </div>
      {!shown.length && (
        <p>
          {o.findings.length ? "No matching findings" : "No findings reported"}
        </p>
      )}
      {shown.map((x) => {
        const [title, description, action] = data.descriptions[x.topic];
        return (
          <article key={x.topic}>
            <strong>{title}</strong>
            <p>
              {x.severity} · {x.category}
            </p>
            <p>{description}</p>
            <code>
              {x.reference} · {x.path}:{x.line}
            </code>
            <p>{action}</p>
          </article>
        );
      })}
      <h3>Acceptance criteria</h3>
      {f.criteria.map((text, i) => (
        <div className="rv-criterion" key={i}>
          <span>{text}</span>
          <b>{[o.arithmetic, o.signature, o.scope][i]}</b>
        </div>
      ))}
      <div className="rv-criterion">
        Test support<b>{o.test_support}</b>
      </div>
      <p>{o.limitation}</p>
    </Card>
  );
}
function DetailPage({ id }: { id: string }) {
  const { item: data, error } = useRead<Detail>(
    "/api/reviews/" + encodeURIComponent(id),
  );
  if (!data) return <Loading error={error} />;
  const { review: r, state } = data,
    f = r.facts;
  const counts = f.controls.find((x) => x.variant === "patched")?.counts;
  return (
    <>
      <Link className="rv-row" to="/reviews">
        <ArrowLeft />
        All reviews
      </Link>
      <div className="rv-row">
        <h1>Pricing calculation</h1>
        <span className="rv-chip">{state}</span>
        <span className="rv-chip">
          {r.origin === "mock" ? "Mock review" : r.model}
        </span>
      </div>
      <div className="rv-row">
        <GitBranch />
        <strong>{f.repository}</strong>
        <code>{f.base.slice(0, 10)}</code>
        <span>Revision {f.number}</span>
        <span>Proposal {f.proposal_id}</span>
      </div>
      {state !== "current" && (
        <div role="alert">
          Historical evidence ·{" "}
          {state === "stale"
            ? "Stale revision or evidence"
            : "Source provenance unverified"}
        </div>
      )}
      <div className="rv-metrics">
        {[
          ["Patch validation", state === "current" ? "Verified" : "Historical"],
          [
            "Changed files",
            String(f.files.length) + "  ·  +" + f.added + " −" + f.removed,
          ],
          [
            "Patched tests",
            counts
              ? counts[0] +
                " / " +
                counts.reduce((a, b) => a + b, 0) +
                " passed"
              : "Unavailable",
          ],
          ["AI findings", String(r.opinion.findings.length)],
        ].map(([label, value]) => (
          <Card key={label}>
            <span>{label}</span>
            <strong>{value}</strong>
          </Card>
        ))}
      </div>
      <div className="rv-gate">
        <LockKeyhole />
        <b>Human review required</b>
        <span>Execution, merge and deployment are not authorized.</span>
      </div>
      <div className="rv-layout">
        <div>
          {state === "current" && <Diff facts={f} />}
          <Tests facts={f} />
          <p>{f.limitation}</p>
        </div>
        <Findings data={data} />
      </div>
      <Card>
        <details>
          <summary>
            <ShieldCheck />
            Provenance &amp; generation
          </summary>
          <p>
            {date(r.created)} · {r.model} · {r.origin}
          </p>
          {Object.entries({
            "Review ID": r.id,
            "Review digest": data.checksum,
            "Evidence digest": r.evidence_digest,
            "Proposal digest": f.proposal_digest,
            "Task revision": f.revision,
            "Task digest": f.task_digest,
            "Base commit": f.base,
            Snapshot: f.snapshot,
            "Model digest": r.model_digest ?? "Mock",
            "Original hash": f.files[0].original,
            "Proposed hash": f.files[0].proposed,
          }).map(([k, v]) => (
            <Clipboard key={k} label={k} value={v} />
          ))}
          {f.controls.map((c) => (
            <Clipboard
              key={c.id}
              label={c.variant + " execution"}
              value={c.id}
            />
          ))}
          {Object.entries(r.metrics).map(([k, v]) => (
            <p key={k}>
              {words(k)} · {v ?? "Unavailable"}
            </p>
          ))}
        </details>
      </Card>
    </>
  );
}
export function Reviews() {
  const { id } = useParams(),
    [page, change] = useState(0);
  return (
    <div className="rv">
      {id ? (
        <DetailPage key={id} id={id} />
      ) : (
        <List key={page} page={page} change={change} />
      )}
    </div>
  );
}
