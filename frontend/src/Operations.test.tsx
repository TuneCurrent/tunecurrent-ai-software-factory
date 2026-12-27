import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Operations } from "./Operations";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
it.each(["retry", "exhausted", "cancelled", "done", "investigate"])(
  "shows %s and read-only observations",
  async (phase) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json({
          workers: [{ id: "abc", observed: false }],
          pending: 2,
          backlog: 1,
          retries: 1,
          broker: null,
          inference: "ambiguous",
          reservation: "unknown",
          cancellation: "cancelled",
          events: [
            {
              phase,
              attempts: 2,
              event: "event",
              message: "<script>attack</script>",
              operation: "op",
              eligible: "2026-01-01",
            },
          ],
          deliveries: [
            { event: "event", worker: "abc", epoch: 3, outcome: "duplicate" },
          ],
        }),
      ),
    );
    const { container } = render(<Operations id="id" />);
    expect(
      await screen.findByText(phase + " · 2 / 3 publications · event"),
    ).toBeDefined();
    expect(screen.getByText("Redis · Unavailable")).toBeDefined();
    expect(screen.getByText("No recent worker heartbeat")).toBeDefined();
    expect(screen.getByText(/duplicate/)).toBeDefined();
    expect(screen.getByRole("alert").textContent).toContain(
      "blocks generation",
    );
    expect(screen.getByText("Cancellation · cancelled")).toBeDefined();
    if (phase === "retry")
      expect(screen.getByText(/Next eligible/)).toBeDefined();
    expect(container.querySelector("script,button")).toBeNull();
  },
);
