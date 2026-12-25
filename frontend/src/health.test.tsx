import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MemoryRouter } from "react-router";
import App from "./App";
const fetcher = vi.fn<typeof fetch>();
let hidden = false;
beforeEach(() => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", fetcher);
  vi.spyOn(document, "hidden", "get").mockImplementation(() => hidden);
});
afterEach(() => {
  cleanup();
  hidden = false;
  fetcher.mockReset();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
function mount() {
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  );
  return within(screen.getByRole("region", { name: "System health" }));
}
function healthy(overrides: Record<string, unknown> = {}) {
  fetcher.mockImplementation(async (path) => {
    if (path === "/healthz") return Response.json({ status: "ok" });
    if (path === "/readyz") return Response.json({ status: "ready" });
    return Response.json({
      provider: "ollama",
      model: "qwen4:latest",
      checked_at: new Date().toISOString(),
      availability: "available",
      ...overrides,
    });
  });
}
async function tick(ms = 0) {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
}
function refresh() {
  fireEvent.click(screen.getByText("Refresh status"));
}
it("loads independent same-origin checks, keeping demo activity labeled", async () => {
  healthy();
  const panel = mount();
  expect(panel.getAllByText("Loading")).toHaveLength(4);
  await tick();
  expect(fetcher.mock.calls.map(([path]) => path)).toEqual([
    "/healthz",
    "/readyz",
    "/api/system/model-status",
  ]);
  for (const text of ["Healthy", "Ready", "Available", "Installed"])
    expect(panel.getByText(text)).toBeDefined();
  expect(screen.getByText("Engineering activity · Demo data")).toBeDefined();
});
it("isolates errors and recovers on manual refresh", async () => {
  healthy();
  fetcher
    .mockRejectedValueOnce(new Error("private"))
    .mockResolvedValueOnce(Response.json({ status: "wrong" }));
  const panel = mount();
  await tick();
  expect(panel.getByText("Unavailable")).toBeDefined();
  expect(panel.getByText("Error")).toBeDefined();
  expect(panel.getByText("Installed")).toBeDefined();
  refresh();
  await tick();
  expect(panel.getByText("Healthy")).toBeDefined();
  expect(panel.getByText("Ready")).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(6);
});
it.each([
  ["missing_model", "Missing model"],
  ["timeout", "Timeout"],
  ["error", "Error"],
  ["unavailable", "Unavailable"],
])("handles %s after version verification", async (availability, label) => {
  healthy({ availability, version: "0.40.21" });
  const panel = mount();
  await tick();
  expect(panel.getByText("Available")).toBeDefined();
  expect(panel.getByText(label)).toBeDefined();
});
it.each([
  { model: "qwen4:latest-other" },
  { checked_at: "bad" },
  { availability: "maybe" },
  { version: "private" },
])("rejects malformed metadata %j", async (patch) => {
  healthy(patch);
  const panel = mount();
  await tick();
  expect(panel.getAllByText("Error")).toHaveLength(2);
});
it("expires old observations, pauses hidden polling and recovers on visibility", async () => {
  healthy();
  const panel = mount();
  await tick(15000);
  expect(fetcher).toHaveBeenCalledTimes(6);
  hidden = true;
  await tick(31000);
  expect(fetcher).toHaveBeenCalledTimes(6);
  expect(panel.getAllByText("Stale")).toHaveLength(4);
  hidden = false;
  fireEvent(document, new Event("visibilitychange"));
  await tick();
  expect(panel.getByText("Installed")).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(9);
});
it("never promotes stale server timestamps to current availability", async () => {
  healthy({ checked_at: new Date(Date.now() - 60000).toISOString() });
  const panel = mount();
  await tick();
  expect(panel.getAllByText("Stale")).toHaveLength(2);
});
it("aborts slow requests, prevents overlap and cancels polling on unmount", async () => {
  const signals: AbortSignal[] = [];
  fetcher.mockImplementation(
    (_, init) =>
      new Promise((_, reject) => {
        const signal = init!.signal!;
        signals.push(signal);
        signal.addEventListener("abort", () =>
          reject(new DOMException("Aborted", "AbortError")),
        );
      }),
  );
  const panel = mount();
  refresh();
  fireEvent(document, new Event("visibilitychange"));
  expect(signals).toHaveLength(3);
  await tick(9000);
  expect(panel.getAllByText("Timeout")).toHaveLength(4);
  await tick(6000);
  expect(signals).toHaveLength(6);
  cleanup();
  expect(vi.getTimerCount()).toBe(0);
  expect(signals.every((s) => s.aborted)).toBe(true);
  await tick(30000);
  expect(fetcher).toHaveBeenCalledTimes(6);
});
it("replaces a prior success on failed polling", async () => {
  healthy();
  const panel = mount();
  await tick();
  fetcher.mockImplementation(async () => new Response(null, { status: 503 }));
  await tick(15000);
  expect(panel.queryByText("Healthy")).toBeNull();
  expect(panel.getAllByText("Unavailable")).toHaveLength(4);
  expect(panel.getAllByText(/Last success/).length).toBeGreaterThan(0);
});
