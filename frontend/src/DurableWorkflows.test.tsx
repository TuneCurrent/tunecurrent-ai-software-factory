import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { DurableWorkflows } from "./DurableWorkflows";
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
function show(lease: string, status = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) =>
      Promise.resolve(
        Response.json(
          path.includes("?")
            ? ["workflow-id"]
            : {
                task: {
                  repository: "<script>example</script>",
                  number: 1,
                  revision: { id: "revision" },
                },
                lease,
                epoch: 4,
                status: "completed_review_only",
                latest: "cp",
                previous: "prev",
                stale: lease === "expired",
                recovery_required: lease === "expired",
                phase: lease === "expired" ? "ambiguous" : "completed",
                operation: "operation",
                artifact: "artifact",
                timeline: [
                  { kind: "reconciled", epoch: 4, reference: "operation" },
                ],
                results: [["original", [0, 5, 0]]],
                summary: {
                  interrupt: "interrupt-id",
                  state: {
                    stage: "resolve_review",
                    review: { id: "immutable" },
                  },
                },
              },
          { status },
        ),
      ),
    ),
  );
  return render(
    <MemoryRouter>
      <DurableWorkflows />
    </MemoryRouter>,
  );
}
it.each(["active", "expired", "released"])(
  "shows %s lease and durable timeline",
  async (lease) => {
    const { container } = show(lease);
    expect(
      await screen.findByText("Lease " + lease + " · Epoch 4"),
    ).toBeDefined();
    expect(screen.getByText("Reconciled and reused · artifact")).toBeDefined();
    expect(
      screen
        .getByRole("link", { name: "Open advisory review" })
        .getAttribute("href"),
    ).toBe("/reviews/immutable");
    expect(container.querySelector("script,button")).toBeNull();
    if (lease === "expired") {
      expect(screen.getByText(/Ambiguous inference/)).toBeDefined();
      expect(screen.getByText(/Stale revision/)).toBeDefined();
      expect(screen.getByText("Recovery required")).toBeDefined();
    } else {
      expect(screen.getByText("completed review only")).toBeDefined();
      expect(screen.getByText(/interrupt-id/)).toBeDefined();
    }
  },
);
it.each([409, 503])("reports safe error %i", async (code) => {
  show("expired", code);
  expect((await screen.findByRole("alert")).textContent).toBe(
    code === 409 ? "Integrity verification failed" : "Database unavailable",
  );
});
