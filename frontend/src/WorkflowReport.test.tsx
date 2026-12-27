import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { WorkflowReport } from "./WorkflowReport";

afterEach(() => {
  vi.unstubAllGlobals();
  cleanup();
});
const state = {
  task: {
    workflow_id: "workflow-1",
    job_id: "job-1",
    revision: { id: "revision-1" },
    number: 1,
    repository: "example/pricing",
    mode: "reuse",
  },
  status: "waiting_for_plan_review",
  stage: "await_plan_review",
  updated: "2026-12-26T00:00:00Z",
  history: [
    { stage: "validate_task", result: "verified" },
    { stage: "resolve_plan", result: "absent" },
  ],
};
function show(value: unknown, code = 200) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(Response.json(value, { status: code }))),
  );
  return render(
    <MemoryRouter>
      <WorkflowReport />
    </MemoryRouter>,
  );
}
it("shows a paused export, without execution authority", async () => {
  const { container } = show({ state, controls: [] });
  expect(screen.getByRole("status")).toBeDefined();
  expect(await screen.findByText("Waiting for human review")).toBeDefined();
  expect(screen.getAllByRole("listitem")).toHaveLength(9);
  expect(
    container.querySelector('[aria-current="step"]')?.textContent,
  ).toContain("Plan review");
  expect(screen.getByText("No compatible plan")).toBeDefined();
  expect(screen.getByText(/CLI snapshot only/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});
it("renders generated and reused artifacts and the exact review link", async () => {
  show({
    state: {
      ...state,
      status: "completed_review_only",
      stage: "finalize_advisory_review",
      history: [
        ...state.history,
        { stage: "resolve_patch", result: "reused" },
        { stage: "resolve_review", result: "generated" },
      ],
      review: { id: "review-1" },
      patch: { id: "proposal-1" },
      assessment: "no_blocking_findings",
    },
    controls: [
      {
        id: "control-1",
        variant: "original",
        counts: [0, 5, 0],
        origin: "live",
      },
    ],
  });
  expect(await screen.findByText("generated")).toBeDefined();
  expect(screen.getByText("reused")).toBeDefined();
  expect(screen.getByRole("link").getAttribute("href")).toBe(
    "/reviews/review-1",
  );
  expect(screen.getByText(/0 passed · 5 failed/)).toBeDefined();
  expect(screen.queryByRole("button")).toBeNull();
});
it.each([
  [
    "waiting_for_patch_review",
    "await_patch_review",
    "Waiting for human review",
  ],
  [
    "waiting_for_test_evidence",
    "await_test_evidence",
    "Waiting for independently authorized test evidence",
  ],
  [
    "waiting_for_operator_investigation",
    "verify_test_evidence",
    "Operator investigation required",
  ],
])("shows %s", async (status, stage, expected) => {
  show({ state: { ...state, status, stage }, controls: [] });
  expect(await screen.findByText(expected)).toBeDefined();
});
it("flags stale evidence", async () => {
  show({ state, controls: [], stale: true });
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Stale revision",
  );
});
it("handles failure with inert markup", async () => {
  const { container } = show({
    state: {
      ...state,
      status: "failed",
      error: "<script>bad()</script>\u202e",
    },
    controls: [],
  });
  expect((await screen.findByRole("alert")).textContent).toContain(
    "<script>bad()</script>�",
  );
  expect(container.querySelector("script")).toBeNull();
});
it("shows no report after loss", async () => {
  show(null);
  expect(await screen.findByText(/No exported workflow/)).toBeDefined();
});
it("sanitizes server errors", async () => {
  show({ detail: "private" }, 503);
  expect((await screen.findByRole("alert")).textContent).toContain(
    "Database unavailable",
  );
  expect(screen.queryByText(/private/)).toBeNull();
});
