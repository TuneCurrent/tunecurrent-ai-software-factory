import { useEffect, useRef, useState } from "react";

const paths = {
  health: "/healthz",
  ready: "/readyz",
  model: "/api/system/model-status",
} as const;
type Source = keyof typeof paths;
type Availability =
  "available" | "unavailable" | "missing_model" | "timeout" | "error";
type Metadata = {
  provider: "ollama";
  model: "qwen4:latest";
  availability: Availability;
  checked_at: string;
  version?: string;
};
type Probe = { status: "ok" | "ready" };
type Result = { state: Availability; version?: string; observed: number };
type Check = { result?: Result; attempt?: number; success?: number };
type Snapshot = Record<Source, Check>;
const sources = Object.keys(paths) as Source[];
const initial: Snapshot = { health: {}, ready: {}, model: {} };

function metadata(value: unknown): value is Metadata {
  if (!value || typeof value !== "object") return false;
  const m = value as Partial<Metadata>;
  return (
    m.provider === "ollama" &&
    m.model === "qwen4:latest" &&
    typeof m.availability === "string" &&
    ["available", "missing_model", "unavailable", "timeout", "error"].includes(
      m.availability,
    ) &&
    typeof m.checked_at === "string" &&
    /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/.test(m.checked_at) &&
    Number.isFinite(Date.parse(m.checked_at)) &&
    Date.parse(m.checked_at) <= Date.now() + 5000 &&
    (m.version === undefined ||
      (typeof m.version === "string" &&
        /^\d{1,6}\.\d{1,6}\.\d{1,6}$/.test(m.version)))
  );
}
async function read(source: Source, signal: AbortSignal): Promise<Result> {
  const outcome = (state: Availability): Result => ({
    state,
    observed: Date.now(),
  });
  try {
    const response = await fetch(paths[source], {
      signal,
      cache: "no-store",
      redirect: "error",
    });
    if (response.status !== 200) return outcome("unavailable");
    const data: unknown = await response.json();
    if (source === "model") {
      if (!metadata(data)) return outcome("error");
      return {
        state: data.availability,
        version: data.version,
        observed: Date.parse(data.checked_at),
      };
    }
    const expected: Probe["status"] = source === "health" ? "ok" : "ready";
    return outcome(
      data &&
        typeof data === "object" &&
        "status" in data &&
        data.status === expected
        ? "available"
        : "error",
    );
  } catch (error) {
    return outcome(
      signal.aborted
        ? "timeout"
        : error instanceof SyntaxError
          ? "error"
          : "unavailable",
    );
  }
}

export function useHealth() {
  const [checks, setChecks] = useState(initial);
  const [busy, setBusy] = useState(true);
  const [now, setNow] = useState(Date.now);
  const refresh = useRef<() => void>(() => {});
  useEffect(() => {
    let disposed = false;
    const active = new Map<AbortController, ReturnType<typeof setTimeout>>();
    async function check(source: Source) {
      const controller = new AbortController();

      const timer = setTimeout(() => controller.abort(), 9000);
      active.set(controller, timer);
      try {
        const result = await read(source, controller.signal);
        if (!disposed)
          setChecks((old) => ({
            ...old,
            [source]: {
              ...old[source],
              result,
              success:
                result.state === "available"
                  ? result.observed
                  : old[source].success,
            },
          }));
      } finally {
        clearTimeout(timer);
        active.delete(controller);
        if (!disposed && !active.size) setBusy(false);
      }
    }
    function poll() {
      if (document.hidden || active.size || disposed) return;
      const attempt = Date.now();
      setNow(attempt);
      setBusy(true);
      setChecks((old) => ({
        health: { ...old.health, attempt },
        ready: { ...old.ready, attempt },
        model: { ...old.model, attempt },
      }));
      sources.forEach((source) => void check(source));
    }
    refresh.current = poll;
    const interval = setInterval(poll, 15000);

    document.addEventListener("visibilitychange", poll);
    poll();
    return () => {
      disposed = true;
      clearInterval(interval);

      document.removeEventListener("visibilitychange", poll);
      active.forEach((timer, controller) => {
        clearTimeout(timer);
        controller.abort();
      });
    };
  }, []);
  // Wake only when the next observation expires, including in a hidden tab.
  useEffect(() => {
    const expirations = sources
      .flatMap((source) => {
        const result = checks[source].result;
        return result ? [result.observed + 30000] : [];
      })
      .filter((value) => value > now);
    if (!expirations.length) return;
    const timer = setTimeout(
      () => setNow(Date.now()),
      Math.max(0, Math.min(...expirations) - Date.now()),
    );
    return () => clearTimeout(timer);
  }, [checks, now]);
  return { checks, busy, now, refresh: () => refresh.current() };
}
export type Health = ReturnType<typeof useHealth>;
export function describe(check: Check, now: number, kind: Source | "provider") {
  const result = check.result;
  if (!result) return "Loading";
  if (now - result.observed >= 30000) return "Stale";
  if (kind === "provider" && result.version) return "Available";
  if (kind === "provider" && result.state === "missing_model")
    return "Available";
  switch (result.state) {
    case "available":
      return {
        health: "Healthy",
        ready: "Ready",
        provider: "Available",
        model: "Installed",
      }[kind];
    case "missing_model":
      return "Missing model";
    case "unavailable":
      return "Unavailable";
    case "timeout":
      return "Timeout";
    case "error":
      return "Error";
  }
}
