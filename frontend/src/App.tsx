import { Ledger } from "./Ledger";
import { DurableWorkflows, RunTimeline } from "./DurableWorkflows";
import { WorkflowReport } from "./WorkflowReport";
import { Reviews } from "./Reviews";
import { Bot, FileSearch } from "lucide-react";
import { describe, useHealth, type Health } from "./health";
import { SystemHealth } from "./SystemHealth";
import { useRef, useState, useEffect } from "react";
import {
  Link,
  NavLink,
  Route,
  Routes,
  useLocation,
  useParams,
} from "react-router";
import {
  LayoutDashboard,
  Layers,
  Workflow,
  Settings,
  Menu,
  X,
  Sun,
  Moon,
  AudioLines,
  ChevronRight,
  Search,
  ArrowRight,
  Box,
  Cpu,
  CircleCheck,
  Timer,
  Activity,
  CalendarDays,
  FlaskConical,
  GitBranch,
  CircleDot,
} from "lucide-react";
import { Card } from "./components/ui/card";
import {
  agents,
  jobs,
  repos,
  stages,
  statuses,
  summary,
  type Job,
} from "./data";

const pages = [
  ["Overview", "/", LayoutDashboard],
  ["Tasks", "/tasks", Layers],
  ["Alerts", "/alerts", Activity],
  ["Evaluations", "/evaluations", FileSearch],
  ["Performance", "/performance", Activity],
  ["Traces", "/traces", Activity],
  ["Reviews", "/reviews", FileSearch],

  ["Workflows", "/workflows", Workflow],
  ["Artifacts", "/artifacts", Box],
  ["GitHub", "/github", GitBranch],
  ["Events", "/events", Activity],
  ["Candidates", "/candidates", CircleDot],
  ["Approvals", "/approvals", FileSearch],
  ["Deployments", "/deployments", Box],
  ["Observability", "/observability", Activity],
  ["Settings", "/settings", Settings],
] as const;
function Sidebar({ close }: { close?: () => void }) {
  return (
    <div className="rail">
      <div className="brand">
        <AudioLines />
        TuneCurrent
        {close && (
          <button aria-label="Close navigation" onClick={close}>
            <X />
          </button>
        )}
      </div>
      <nav aria-label="Main">
        {pages.map(([name, path, Icon], i) => (
          <div key={path}>
            {(i === 0 || i === 6) && (
              <small>{i ? "System" : "Workspace"}</small>
            )}
            <NavLink to={path} onClick={close}>
              <Icon />
              {name}
            </NavLink>
          </div>
        ))}
      </nav>
      <div className="railFoot">
        <Box />
        Local workspace
      </div>
    </div>
  );
}
export default function App() {
  const dialog = useRef<HTMLDialogElement>(null);
  const [light, setLight] = useState(
    () => localStorage.getItem("theme") === "light",
  );
  const { pathname } = useLocation();
  const title =
    pages.find(([, path]) => path === pathname)?.[0] ??
    (pathname.startsWith("/workflows/")
      ? "Workflow timeline"
      : pathname.startsWith("/jobs/")
        ? "Job details"
        : pathname.startsWith("/reviews/")
          ? "Code review"
          : "Not found");
  useEffect(() => {
    document.title = title + " · TuneCurrent";
    document.querySelector("main")?.focus({ preventScroll: true });
    document.documentElement.scrollTop = 0;
  }, [pathname, title]);
  return (
    <div className={light ? "shell light" : "shell"}>
      <a className="skip" href="#content">
        Skip to content
      </a>
      <aside>
        <Sidebar />
      </aside>
      <dialog ref={dialog} aria-label="Navigation">
        <Sidebar close={() => dialog.current?.close()} />
      </dialog>
      <div className="workspace">
        <header>
          <button
            className="mobile"
            aria-label="Open navigation"
            onClick={() => dialog.current?.showModal()}
          >
            <Menu />
          </button>
          <span className="crumb">
            Software Factory <ChevronRight />
          </span>
          {title}
          {!["/samples", "/agents", "/repositories"].includes(pathname) &&
          !pathname.startsWith("/jobs") ? (
            <span className="demo">Read only</span>
          ) : (
            <span className="demo">
              <FlaskConical />
              Demo data
            </span>
          )}
          <button
            aria-label={light ? "Use dark theme" : "Use light theme"}
            onClick={() => {
              localStorage.setItem("theme", light ? "dark" : "light");
              setLight(!light);
            }}
          >
            {light ? <Moon /> : <Sun />}
          </button>
        </header>
        <main id="content" tabIndex={-1}>
          <Routes>
            {[
              "tasks",
              "alerts",
              "evaluations",
              "performance",
              "traces",
              "artifacts",
              "github",
              "events",
              "candidates",
              "approvals",
              "deployments",
              "observability",
            ].map((page) => (
              <Route
                key={page}
                path={"/" + page}
                element={<Ledger key={page} page={page} />}
              />
            ))}
            <Route path="/reviews/:id?" element={<Reviews key={pathname} />} />
            <Route path="/" element={<Overview />} />
            <Route path="/samples" element={<Overview samples />} />
            <Route path="/workflows/:id" element={<RunTimeline />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/jobs/:id" element={<Details />} />
            <Route path="/agents" element={<Directory kind="Agents" />} />
            <Route
              path="/repositories"
              element={<Directory kind="Repositories" />}
            />
            <Route
              path="/workflows"
              element={
                <>
                  <h1>Workflows</h1>
                  <>
                    <DurableWorkflows />
                    <details className="wf-history">
                      <summary>
                        Day 16 · Historical report (non-resumable)
                      </summary>
                      <WorkflowReport />
                    </details>
                  </>
                </>
              }
            />
            <Route
              path="/settings"
              element={
                <>
                  <h1>Settings</h1>
                  <p>
                    Read-only defaults · Configuration controls are planned.
                  </p>
                  <SettingsStatus />
                  <Card>
                    <h2>Integrations</h2>See GitHub and Artifacts for verified
                    connection records.
                  </Card>
                </>
              }
            />
            <Route path="*" element={<Missing />} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
function Missing({ job = false }) {
  return (
    <>
      <h1>{job ? "Job not found" : "Page not found"}</h1>
      <Link to={job ? "/jobs" : "/"}>
        {job ? "Back to jobs" : "Back to overview"}
      </Link>
    </>
  );
}
function Directory({ kind }: { kind: "Agents" | "Repositories" }) {
  const isAgent = kind === "Agents";
  return (
    <>
      <h1>{kind}</h1>
      <p>
        {isAgent
          ? "Planned responsibilities · No agents connected"
          : "Example repositories · GitHub integration is planned"}
      </p>
      <div className="directory">
        {(isAgent ? agents : repos).map((item) => (
          <Card key={item.name}>
            {isAgent ? <Bot /> : <GitBranch />}
            <h2>{item.name}</h2>
            {"role" in item ? item.role : item.description}
            <span className="muted">Not connected</span>
          </Card>
        ))}
      </div>
    </>
  );
}
function SettingsStatus() {
  const health = useHealth();
  return (
    <>
      <SystemHealth health={health} />
      <Model health={health} />
    </>
  );
}
function Model({ health }: { health: Health }) {
  return (
    <Card>
      <h2>Model configuration</h2>
      <div className="model">
        <Cpu />
        <div>
          <strong>qwen4:latest</strong>
          <div className="muted">Ollama · Local</div>
        </div>
      </div>
      <dl>
        {[
          ["Provider", "Ollama"],
          ["Concurrency", "1 request"],
          ["Context", "4,096 tokens"],
          [
            "Observed status",
            describe(health.checks.model, health.now, "model"),
          ],
        ].map(([k, v]) => (
          <div key={k}>
            <dt>{k}</dt>
            <dd>{v}</dd>
          </div>
        ))}
      </dl>
    </Card>
  );
}
function Status({ job }: { job: Job }) {
  return (
    <span className={"status s" + statuses.indexOf(job.status)}>
      {job.status}
    </span>
  );
}
function JobTable({ rows }: { rows: Job[] }) {
  return (
    <div className="tableWrap">
      <table aria-label="Engineering jobs">
        <thead>
          <tr>
            {["Job", "Repository", "Status", "Updated"].map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((j) => (
            <tr key={j.id}>
              <td>
                <Link to={"/jobs/" + j.id}>{j.title}</Link>
                <code>{j.id}</code>
              </td>
              <td>{j.repo}</td>
              <td>
                <Status job={j} />
              </td>
              <td>{j.age}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
function Jobs() {
  const [query, setQuery] = useState(""),
    [status, setStatus] = useState("");
  const rows = jobs.filter(
    (j) =>
      (!status || j.status === status) &&
      [j.id, j.title, j.repo]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  return (
    <>
      <h1>Jobs</h1>
      <Link to="/reviews">Browse persisted reviews →</Link>
      <p>Browse sample engineering work.</p>
      <div className="filters">
        <label>
          <Search />
          <input
            type="search"
            aria-label="Search jobs"
            placeholder="Search jobs or repositories"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <select
          aria-label="Filter by status"
          value={status}
          onChange={(e) => setStatus(e.target.value)}
        >
          <option value="">All statuses</option>
          {statuses.map((s) => (
            <option key={s}>{s}</option>
          ))}
        </select>
      </div>
      <Card className="listing">
        {rows.length ? (
          <JobTable rows={rows} />
        ) : (
          <div role="status">
            No matching jobs.{" "}
            <button
              onClick={() => {
                setQuery("");
                setStatus("");
              }}
            >
              Clear filters
            </button>
          </div>
        )}
      </Card>
    </>
  );
}
function Timeline({ job }: { job?: Job }) {
  return (
    <Card>
      <h2>Stage timeline</h2>
      <ol>
        {stages.map((s, i) => (
          <li key={s.name}>
            <CircleDot />
            <div>
              <strong>{s.name}</strong>
              <div className="muted">
                {job
                  ? job.step > i
                    ? "Completed"
                    : job.step === i
                      ? job.status
                      : "Pending"
                  : s.description}
              </div>
            </div>
          </li>
        ))}
      </ol>
    </Card>
  );
}
function Details() {
  const { id } = useParams();
  const job = jobs.find((j) => j.id === id);
  if (!job) return <Missing job />;
  return (
    <>
      <Link to="/jobs">← All jobs</Link> ·{" "}
      <Link to="/reviews">Browse persisted reviews</Link>
      <h1>{job.title}</h1>
      <p>
        {id} · {job.repo} · <Status job={job} />
      </p>
      <div className="split">
        <Timeline job={job} />
        <div>
          <Card>
            <h2>Agent assignments</h2>
            {agents.map((a) => (
              <div key={a.name}>{a.name} · Simulated</div>
            ))}
          </Card>
          <Card>
            <h2>Test results</h2>
            {job.tests}
            <h2>Code review</h2>
            {job.review}
          </Card>
          <Card>
            <h2>Sample logs</h2>
            <code>
              [demo] {job.id} registered
              <br />
              [stage] {stages[job.step].name} · {job.status}
            </code>
          </Card>
        </div>
      </div>
    </>
  );
}
function Metrics() {
  return (
    <section className="metrics">
      {summary.metrics.map((m, i) => {
        const Icon = [Layers, Activity, CircleCheck, Timer][i];
        return (
          <Card key={m.label}>
            <div className="metricLabel">
              <Icon />
              {m.label}
            </div>
            <strong>{m.value}</strong>
            <span className="trend">{m.trend}</span>{" "}
            <span className="period">vs last week</span>
            <svg aria-hidden="true" viewBox="0 0 100 30">
              <polyline
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                points={m.points
                  .map((v, x) => x * 8 + "," + (27 - v))
                  .join(" ")}
              />
            </svg>
          </Card>
        );
      })}
    </section>
  );
}
function Throughput() {
  const [days, setDays] = useState(7);
  const values = summary.throughput.slice(-days);
  const coords = values.map((v, i) => [(i * 600) / (days - 1), 180 - 6 * v]);
  const path = coords
    .map(([x, y], i) =>
      i
        ? "C" +
          (x - 300 / (days - 1)) +
          " " +
          coords[i - 1][1] +
          " " +
          (x - 300 / (days - 1)) +
          " " +
          y +
          " " +
          x +
          " " +
          y
        : "M0 " + y,
    )
    .join(" ");
  return (
    <Card>
      <div className="row">
        <h2>Job throughput</h2>
        <label>
          <CalendarDays />
          <select
            aria-label="Throughput period"
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
          >
            <option value={7}>Last 7 days</option>
            <option value={3}>Last 3 days</option>
          </select>
        </label>
      </div>
      <div
        className="chart"
        role="img"
        aria-label={"Jobs per day through Sunday: " + values.join(", ")}
      >
        {[30, 20, 10, 0].map((v) => (
          <div key={v}>{v}</div>
        ))}
        <svg
          viewBox="0 0 600 180"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <linearGradient id="fill" x2="0" y2="1">
              <stop stopColor="#896afa" stopOpacity=".38" />
              <stop offset="1" stopColor="#896afa" stopOpacity=".015" />
            </linearGradient>
          </defs>
          <path d={path + " L600 180 H0 Z"} fill="url(#fill)" />
          <path
            d={path}
            fill="none"
            stroke="var(--line)"
            strokeWidth="3"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
        {coords.map(([x, y], i) => (
          <span
            key={x}
            style={
              {
                left: x / 6 + "%",
                top: y / 1.8 + "%",
                "--offset": 180 - y + "px",
              } as React.CSSProperties
            }
            title={values[i] + " jobs"}
          >
            <b>
              {
                ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].slice(-days)[
                  i
                ]
              }
            </b>
          </span>
        ))}
      </div>
    </Card>
  );
}
function Distribution() {
  return (
    <Card>
      <h2>Stage distribution</h2>
      <div className="distribution">
        <div className="stageRing">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            {summary.stages.map((s, i) => (
              <circle
                key={s.label}
                cx="50"
                cy="50"
                r="42"
                fill="none"
                strokeWidth="10"
                stroke={s.color}
                pathLength="120"
                strokeDasharray={s.count * 10 - 1 + " 120"}
                strokeDashoffset={
                  -10 *
                  summary.stages.slice(0, i).reduce((t, v) => t + v.count, 0)
                }
              />
            ))}
          </svg>
          <div>
            <strong>12</strong>Active jobs
          </div>
        </div>
        <dl>
          {summary.stages.map((s) => (
            <div key={s.label}>
              <dt>
                <i style={{ background: s.color }} />
                {s.label}
              </dt>
              <dd>{s.count}</dd>
            </div>
          ))}
        </dl>
      </div>
    </Card>
  );
}
function Overview({ samples = false }: { samples?: boolean }) {
  const health = useHealth();
  const [expanded, show] = useState(false);
  return (
    <>
      <h1>Factory overview</h1>
      <SystemHealth health={health} />
      <details onToggle={(e) => show(e.currentTarget.open)}>
        <summary>Live integration metrics</summary>
        {expanded && (
          <>
            <Ledger page="observability" />
            <Ledger page="metrics" />
          </>
        )}
      </details>
      {!samples ? (
        <div className="ledger">
          <p>
            <Link to="/workflows">Workflow timelines</Link> ·{" "}
            <Link to="/alerts">Operational alerts</Link> ·{" "}
            <Link to="/tasks">Task revisions</Link>
          </p>
          <Model health={health} />
        </div>
      ) : (
        <>
          <Link to="/jobs">Jobs</Link>
          <h2 className="mb-3">Engineering activity · Demo data</h2>
          <Metrics />
          <div className="panels">
            <Throughput />
            <Distribution />
            <Card className="listing">
              <div className="row">
                <h2>Recent jobs</h2>
                <Link to="/jobs">
                  View all <ArrowRight />
                </Link>
              </div>
              <JobTable rows={jobs.slice(0, 4)} />
            </Card>
            <Model health={health} />
          </div>
        </>
      )}
    </>
  );
}
