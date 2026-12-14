import { describe, expect, it } from "vitest";
import { groupRuns, outcome } from "./History.jsx";

const run = (id, extra) => ({ run: id, question: "Will it rain today", status: "unsupported", date: null, ...extra });

describe("history rows", () => {
  it("lists the same question with the same outcome once, opening the newest", () => {
    const groups = groupRuns([run(3), run(2, { question: "will it rain today " }), run(1, { status: "error" }), run(0, { model: "subapi/x" })]);
    expect(groups.map((g) => [g.run, g.count])).toEqual([[3, 2], [1, 1], [0, 1]]);
  });

  it("says the day and corrected values for an answer, and why for the rest", () => {
    const ok = { status: "ok", date: "2026-11-20", corrected: { tmax_c: 31.24, tmin_c: 24.5, precip_mm: 3 } };
    expect(outcome(ok)).toMatch(/20 Nov: 31° to 25°, 3\.0 mm rain$/);
    expect(outcome(run(1, { reason: "only Chennai is covered" }))).toBe("Not answered: only Chennai is covered");
    expect(outcome(run(1, { status: "error", reason: "" }))).toBe("Failed");
  });

  it("says the span of days for an answer about several days", () => {
    const week = { status: "ok", date: "2026-12-06", date_to: "2026-12-10", days: 5, corrected: { tmax_c: 29, tmin_c: 24, precip_mm: 0 } };
    expect(outcome(week)).toBe("6 Dec to 10 Dec: 5 days");
    expect(outcome({ ...week, days: 1 })).toMatch(/^6 Dec: 29° to 24°/);
  });
});
