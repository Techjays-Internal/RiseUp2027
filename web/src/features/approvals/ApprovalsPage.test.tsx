import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import type { ApprovalItem } from "../../api/types";
import { jsonResponse, mockFetch, renderWithQuery } from "../../test/utils";
import { ApprovalsPage } from "./ApprovalsPage";

const item = (overrides: Partial<ApprovalItem> = {}): ApprovalItem => ({
  id: 7,
  order_id: "A1018",
  customer_id: "C008",
  customer_name: "Meera Pillai",
  skill: "returns",
  action: "refund",
  status: "pending_approval",
  amount: 5999,
  reason: "changed_mind",
  note: null,
  created_at: "2026-11-30 10:00:00",
  decided_at: null,
  decided_by: null,
  decision_note: null,
  ...overrides,
});

describe("ApprovalsPage", () => {
  it("lists waiting refunds and approves one", async () => {
    let waiting = [item()];
    const fetch = mockFetch({
      "GET /api/approvals": () => jsonResponse(waiting),
      "POST /api/approvals/*": () => {
        waiting = [];
        return jsonResponse(item({ status: "approved", decided_by: "staff" }));
      },
    });
    renderWithQuery(<ApprovalsPage />);

    expect(await screen.findByText("Rs 5,999")).toBeInTheDocument();
    expect(screen.getByText(/Order A1018/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));

    await waitFor(() => expect(screen.getByText("Nothing waiting for approval.")).toBeInTheDocument());
    const post = fetch.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(String(post[0])).toBe("/api/approvals/7");
    expect(JSON.parse(String(post[1]!.body))).toMatchObject({ decision: "approve" });
  });

  it("shows decided items without buttons on the history tabs", async () => {
    mockFetch({
      "GET /api/approvals": (url) =>
        jsonResponse(url.includes("status=approved") ? [item({ status: "approved", decided_by: "asha", decided_at: "2026-12-01" })] : []),
    });
    renderWithQuery(<ApprovalsPage />);
    await screen.findByText("Nothing waiting for approval.");
    await userEvent.click(screen.getByRole("tab", { name: "Approved" }));
    expect(await screen.findByText(/by asha/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("labels other skills' actions", async () => {
    mockFetch({ "GET /api/approvals": () => jsonResponse([item({ action: "cancel", skill: "cancel_modify" })]) });
    renderWithQuery(<ApprovalsPage />);
    expect(await screen.findByText(/Order cancelled/)).toBeInTheDocument();
  });
});
