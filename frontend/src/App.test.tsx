import { afterEach, expect, it, vi, beforeEach } from "vitest";
import { cleanup, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import App from "./App";
beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => new Promise(() => {})),
  );
});
afterEach(() => {
  vi.unstubAllGlobals();
  cleanup();
  localStorage.clear();
});
function mount(path = "/") {
  render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
  return userEvent.setup();
}
it("marks simulated activity and changes the throughput period", async () => {
  const user = mount("/samples");
  expect(screen.getByText("Demo data")).toBeDefined();
  expect(
    screen.getByRole("heading", { name: "Factory overview" }),
  ).toBeDefined();
  expect(screen.getByText("System health")).toBeDefined();
  await user.selectOptions(screen.getByLabelText("Throughput period"), "3");
  expect(screen.getByRole("img").getAttribute("aria-label")).toContain(
    "16, 23, 27",
  );
});
it("combines search and status, resets and opens a job", async () => {
  const user = mount("/samples");
  await user.click(screen.getByRole("link", { name: "Jobs" }));
  await user.type(screen.getByLabelText("Search jobs"), "RETRY");
  expect(screen.getAllByRole("row")).toHaveLength(2);
  await user.selectOptions(screen.getByLabelText("Filter by status"), "Failed");
  expect(screen.getByRole("status").textContent).toContain("No matching");
  await user.click(screen.getByText("Clear filters"));
  await user.click(screen.getByText("Add retry policy to task runner"));
  expect(screen.getByText("Stage timeline")).toBeDefined();
  expect(screen.getByText("Sample logs")).toBeDefined();
});
it.each([
  ["/jobs/bad", "Job not found"],
  ["/missing", "Page not found"],
  ["/agents", "Agents"],
  ["/workflows", "Workflows"],
  ["/repositories", "Repositories"],
  ["/settings", "Settings"],
])("renders %s", (path, title) => {
  mount(path);
  expect(screen.getByRole("heading", { level: 1, name: title })).toBeDefined();
  expect(
    screen.getByText(
      ["/agents", "/repositories", "/jobs/bad"].includes(path)
        ? "Demo data"
        : "Read only",
    ),
  ).toBeDefined();
});
it("provides labeled navigation and restores the theme", async () => {
  const user = mount();
  expect(
    within(screen.getByRole("navigation"))
      .getByText("Overview")
      .getAttribute("aria-current"),
  ).toBe("page");
  expect(screen.getByLabelText("Open navigation")).toBeDefined();
  await user.click(screen.getByLabelText("Use light theme"));
  cleanup();
  mount();
  expect(screen.getByLabelText("Use dark theme")).toBeDefined();
});
