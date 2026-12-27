import { afterEach, expect, it, vi } from "vitest";
import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import App from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
});
const attack =
  '<script>fake()</script><img onerror="bad"> https://example.invalid/\u202E';
const finding = {
  topic: "coverage",
  severity: "low",
  category: "testing",
  reference: "diff",
  line: 2,
  path: "pricing.py",
};
const item = {
  state: "current",
  checksum: "reviewHash",
  descriptions: {
    coverage: ["Coverage", attack, "Check edge cases"],
    scope: ["Scope", "Single module", "Review boundaries"],
  },
  review: {
    id: "test",
    origin: "ollama",
    model: "qwen4:latest",
    created: "2026-12-26",
    metrics: { output_tokens: 59 },
    facts: {
      repository: "example/pricing",
      base: "abcdef",
      number: 1,
      proposal_id: "abc",
      diff_hash: "hash",
      files: [{ path: "pricing.py" }],
      added: 1,
      removed: 1,
      criteria: ["arithmetic", "signature", "scope"],
      limits: {},
      controls: ["original", "patched"].map((variant, i) => ({
        variant,
        id: variant,
        expected: true,
        origin: "live",
        counts: i ? [5, 0, 0] : [0, 5, 0],
        seconds: 0.5,
        result: { cleanup: "removed", code: i ? 10 : 15 },
      })),
    },
    opinion: {
      summary: "Advisory summary",
      assessment: "changes_recommended",
      findings: [
        finding,
        {
          ...finding,
          topic: "scope",
          severity: "info",
          category: "correctness",
        },
      ],
    },
  },
};
function mount(path = "/reviews/test") {
  const user = userEvent.setup();
  return {
    user,
    ...render(
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>,
    ),
  };
}
function mock(value: unknown, status = 200) {
  const fetcher = vi.fn(
    async () => new Response(JSON.stringify(value), { status }),
  );
  vi.stubGlobal("fetch", fetcher);
  return fetcher;
}
it("navigates from persisted list to verified evidence without fetching source", async () => {
  const fetcher = mock(item);
  fetcher.mockResolvedValueOnce(
    Response.json([
      {
        ...item.review,
        repository: "example/pricing",
        assessment: "changes_recommended",
        state: "current",
        findings: 2,
      },
    ]),
  );
  const { user } = mount("/reviews");
  await user.click(await screen.findByText("example/pricing"));
  expect(await screen.findByText("Expected negative control")).toBeDefined();
  expect(screen.getByText("Positive control passed")).toBeDefined();
  expect(screen.getByText(/0 passed · 5 failed/)).toBeDefined();
  expect(screen.getByText(/5 passed · 0 failed/)).toBeDefined();
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(
    screen.queryByRole("button", { name: /approve|execute|merge|deploy/i }),
  ).toBeNull();
});
it("loads escaped code explicitly with old and new columns", async () => {
  const fetcher = mock(item);
  const { user, container } = mount();
  await screen.findByText("Load diff");
  fetcher.mockResolvedValueOnce(
    Response.json({
      digest: "hash",
      diff:
        "--- a/pricing.py\n+++ b/pricing.py\n@@ -1,2 +1,2 @@\n signature\n-old\n+" +
        attack,
    }),
  );
  await user.click(screen.getByText("Load diff"));
  expect(await screen.findByLabelText("Unified code")).toBeDefined();
  await user.click(screen.getByText("Side by side"));
  expect(screen.getByLabelText("Original code").textContent).toContain("-old");
  expect(screen.getByLabelText("Proposed code").textContent).toContain(
    "<script>",
  );
  expect(container.querySelector("script,img,a[href^='http']")).toBeNull();
  expect(container.textContent).not.toContain("\u202E");
  await user.click(screen.getByText("Unified"));
  expect(screen.getByLabelText("Unified code")).toBeDefined();
});
it("filters findings and displays citations", async () => {
  mock(item);
  const { user } = mount();
  expect(await screen.findAllByText("diff · pricing.py:2")).toHaveLength(2);
  await user.selectOptions(screen.getByLabelText("Filter by severity"), "low");
  expect(screen.queryByText("Scope")).toBeNull();
  await user.selectOptions(
    screen.getByLabelText("Filter by category"),
    "correctness",
  );
  expect(screen.getByText("No matching findings")).toBeDefined();
});
it("copies review identifiers and supports both themes", async () => {
  mock(item);
  const { user, container } = mount();
  await user.click(await screen.findByText(/Provenance/));
  await user.click(screen.getByLabelText("Copy Review ID"));
  expect(await navigator.clipboard.readText()).toBe("test");
  await user.click(screen.getByLabelText("Use light theme"));
  expect(container.querySelector(".shell.light")).toBeTruthy();
  await user.click(screen.getByLabelText("Use dark theme"));
  expect(container.querySelector(".shell.light")).toBeNull();
});
it.each(["stale", "unverified"])(
  "marks historical %s records",
  async (state) => {
    mock({ ...item, state });
    mount();
    expect((await screen.findByRole("alert")).textContent).toContain(
      "Historical",
    );
    expect(screen.queryByText("Load diff")).toBeNull();
  },
);
it.each([
  [409, "Integrity verification failed"],
  [503, "Database unavailable"],
  [404, "Review not found"],
] as const)(
  "reports %i without private error bodies",
  async (status, message) => {
    mock({ detail: "sensitive" }, status);
    mount();
    expect((await screen.findByRole("alert")).textContent).toBe(message);
  },
);
it("shows missing reviews", async () => {
  mock([]);
  mount("/reviews");
  expect(await screen.findByText("No reviews generated yet.")).toBeDefined();
});
it("cancels pending requests", () => {
  let signal: AbortSignal | undefined;
  vi.stubGlobal(
    "fetch",
    vi.fn((_: string, options: RequestInit) => {
      signal = options.signal ?? undefined;
      return new Promise(() => {});
    }),
  );
  const { unmount } = mount();
  expect(screen.getByRole("status")).toBeDefined();
  unmount();
  expect(signal?.aborted).toBe(true);
});
