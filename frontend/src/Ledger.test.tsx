import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen, fireEvent } from "@testing-library/react";
import { Ledger } from "./Ledger";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it.each(["github", "events", "candidates", "artifacts"])(
  "renders read-only %s",
  async (page) => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        Response.json([
          {
            status: "pending_review",
            title: "<script>canary</script>",
            duplicates: "2",
          },
        ]),
      ),
    );
    render(<Ledger page={page} />);
    await screen.findByText("pending_review");
    expect(document.querySelector("script,button,input")).toBeNull();
    expect(screen.getByText("2")).toBeTruthy();
  },
);
it.each([412, 503])("fails closed on %i", async (status) => {
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValueOnce(
        Response.json([{ reference: "id", result: "reconciled" }]),
      )
      .mockResolvedValueOnce(new Response(null, { status })),
  );
  render(<Ledger page="artifacts" />);
  fireEvent.click(await screen.findByRole("button"));
  await screen.findByText(
    status === 412 ? "Integrity check failed" : "Storage unavailable",
  );
});
it("retains a stale observation after interruption and recovers", async () => {
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(Response.json([{ signal: "worker_stale" }]))
    .mockRejectedValueOnce(Error())
    .mockResolvedValueOnce(Response.json([{ signal: "resolved" }]));
  vi.stubGlobal("fetch", fetcher);
  render(<Ledger page="alerts" />);
  await screen.findByText("worker_stale");
  fireEvent(document, new Event("visibilitychange"));
  await screen.findByRole("alert");
  expect(screen.getByText("worker_stale")).toBeTruthy();
  fireEvent(document, new Event("visibilitychange"));
  await screen.findByText("resolved");
  expect(screen.queryByRole("alert")).toBeNull();
});
