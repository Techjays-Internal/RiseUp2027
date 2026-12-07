import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StageStepper } from "./StageStepper";

const states = () =>
  screen.getAllByRole("listitem").map((li) => li.getAttribute("data-state"));

describe("StageStepper", () => {
  it("starts at the customer step", () => {
    render(<StageStepper stage={null} />);
    expect(states()).toEqual(["current", "todo", "todo"]);
    expect(screen.getByText("Resolved")).toBeInTheDocument();
  });

  it("marks verification done", () => {
    render(<StageStepper stage={{ code: "VERIFIED", label: "Verified" }} />);
    expect(states()).toEqual(["done", "current", "todo"]);
  });

  it("names the resolution and the order", () => {
    render(<StageStepper stage={{ code: "RESOLVED", label: "Resolved", action: "exchange", order_id: "A1001" }} />);
    expect(states()).toEqual(["done", "done", "done"]);
    expect(screen.getByText("Exchange created")).toBeInTheDocument();
    expect(screen.getByText("Order A1001")).toBeInTheDocument();
  });

  it("shows a pending-approval refund as a warning, not as done", () => {
    render(
      <StageStepper
        stage={{ code: "RESOLVED", label: "Resolved", action: "refund_pending_approval", order_id: "A1008" }}
      />,
    );
    expect(states()).toEqual(["done", "done", "warning"]);
    expect(screen.getByText("Refund awaiting approval")).toBeInTheDocument();
  });
});

describe("StageStepper with other skills", () => {
  it("labels each skill's actions and names the skill", () => {
    render(
      <StageStepper
        stage={{ code: "RESOLVED", label: "Resolved", action: "investigate_delivery", order_id: "A1013", skill: "delivery" }}
      />,
    );
    expect(screen.getByText("Courier investigating")).toBeInTheDocument();
    expect(screen.getByText("Order A1013 · Delivery")).toBeInTheDocument();
  });

  it("labels a claim that was reshipped or refunded as done", () => {
    const { rerender } = render(
      <StageStepper stage={{ code: "RESOLVED", label: "Resolved", action: "claim_reship", order_id: "A1020", skill: "claims" }} />,
    );
    expect(states()).toEqual(["done", "done", "done"]);
    expect(screen.getByText("Reshipment created")).toBeInTheDocument();
    expect(screen.getByText("Order A1020 · Claims")).toBeInTheDocument();
    rerender(<StageStepper stage={{ code: "RESOLVED", label: "Resolved", action: "claim_refund", order_id: "A1020" }} />);
    expect(screen.getByText("Refund issued")).toBeInTheDocument();
  });

  it.each([
    ["claim_refund_pending_approval", "Refund waiting for a person to approve"],
    ["claim_review_pending_approval", "Claim waiting for a person to review"],
  ])("shows %s as waiting for a person, not as done", (action, label) => {
    render(<StageStepper stage={{ code: "RESOLVED", label: "Resolved", action, order_id: "A1022", skill: "claims" }} />);
    expect(states()).toEqual(["done", "done", "warning"]);
    expect(screen.getByText(label)).toBeInTheDocument();
  });

  it("treats any pending approval as a warning, even an unknown action", () => {
    render(<StageStepper stage={{ code: "RESOLVED", label: "Resolved", action: "store_credit_pending_approval" }} />);
    expect(states()).toEqual(["done", "done", "warning"]);
    expect(screen.getByText("Store credit pending approval")).toBeInTheDocument();
  });
});
