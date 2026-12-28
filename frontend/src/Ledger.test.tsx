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
      vi
        .fn()
        .mockResolvedValue(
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
