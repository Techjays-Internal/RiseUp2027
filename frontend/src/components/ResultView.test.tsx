import { render, screen, within } from "@testing-library/react";
import { ResultView } from "./ResultView";
import { makeResult } from "../test/fixtures";

describe("ResultView", () => {
  it("shows each medicine with brand and generic monthly cost", () => {
    render(<ResultView result={makeResult()} />);
    const row = screen.getByRole("listitem", { name: "Telma 40" });
    expect(within(row).getByText("₹270")).toBeInTheDocument();
    expect(within(row).getByText("₹72")).toBeInTheDocument();
    expect(within(row).getByText("Jan Aushadhi")).toBeInTheDocument();
  });

  it("totals the monthly saving", () => {
    render(<ResultView result={makeResult()} />);
    expect(screen.getByTestId("saving")).toHaveTextContent("₹218");
  });

  it("shows the verdict in plain words and flags interactions as alerts", () => {
    render(<ResultView result={makeResult()} />);
    expect(screen.getByTestId("verdict")).toHaveTextContent("Call the doctor before the next dose");
    expect(screen.getByRole("alert")).toHaveTextContent(/Major.*aspirin \+ ibuprofen/);
  });

  it("words a repeated salt as the same medicine taken twice", () => {
    render(<ResultView result={makeResult({ interactions: [
      { salts: ["ibuprofen", "ibuprofen"], severity: "major", explanation: "Too much ibuprofen." },
    ] })} />);
    expect(screen.getByRole("alert")).toHaveTextContent("ibuprofen taken twice");
  });

  it("marks unknown medicines and medicines without a generic", () => {
    render(<ResultView result={makeResult({
      verdict: "caution",
      interactions: [],
      medicines: [
        { input_name: "Zyxolin 20", identified: false },
        { input_name: "Montair 10", identified: true, salt: "montelukast", strength: "10 mg",
          generic_available: false, brand_monthly_inr: 540 },
      ],
    })} />);
    expect(screen.getByText("Unknown medicine")).toBeInTheDocument();
    expect(screen.getByText("No generic")).toBeInTheDocument();
    expect(screen.queryByTestId("saving")).not.toBeInTheDocument();
  });

  it("shows no medicine list for an off-topic answer", () => {
    render(<ResultView result={makeResult({ verdict: "out_of_scope", medicines: [], interactions: [],
      message: "I can only help with medicines." })} />);
    expect(screen.queryByRole("list")).not.toBeInTheDocument();
    expect(screen.getByTestId("verdict")).toHaveTextContent("Not about medicines");
  });

  it("shows how the answer was made, from the trace summary", () => {
    render(<ResultView result={makeResult()} />);
    expect(screen.getByText(/3 model calls, 9 tool calls/)).toBeInTheDocument();
    expect(screen.getByText("traces/run1.jsonl")).toBeInTheDocument();
  });
});
