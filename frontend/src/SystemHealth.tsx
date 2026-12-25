import { Activity, CheckCircle2, Cpu, RefreshCw, Server } from "lucide-react";
import { Card } from "./components/ui/card";
import { describe, type Health } from "./health";

const cards = [
  ["health", "API health", Activity],
  ["ready", "API readiness", CheckCircle2],
  ["provider", "Ollama", Server],
  ["model", "qwen4:latest", Cpu],
] as const;
function time(value: number) {
  return new Date(value).toLocaleTimeString();
}
export function SystemHealth({ health }: { health: Health }) {
  const { checks, busy, refresh, now } = health;
  return (
    <section className="healthPanel" aria-labelledby="health-title">
      <div className="row">
        <h2 id="health-title">System health</h2>
        <button disabled={busy} onClick={refresh}>
          <RefreshCw />
          Refresh status
        </button>
      </div>
      <div className="healthGrid">
        {cards.map(([kind, name, Icon]) => {
          const check = checks[kind === "provider" ? "model" : kind];
          const label = describe(check, now, kind);
          const good = ["Healthy", "Ready", "Available", "Installed"].includes(
            label,
          );
          return (
            <Card key={kind}>
              <h3>
                <Icon />
                {name}
              </h3>
              <strong
                aria-live="polite"
                className={
                  good ? "positive" : label === "Loading" ? "muted" : "warning"
                }
              >
                {label}
              </strong>
              <div
                title={
                  check.attempt
                    ? "Last attempt " + time(check.attempt)
                    : undefined
                }
              >
                {check.result
                  ? "Checked " + time(check.result.observed)
                  : "Waiting for result"}
              </div>
              {!good && check.success && kind !== "provider" && (
                <div>Last success {time(check.success)}</div>
              )}
            </Card>
          );
        })}
      </div>
      <p>
        Live checks via FastAPI · Installation does not confirm the model is
        loaded or ready to generate.
      </p>
    </section>
  );
}
