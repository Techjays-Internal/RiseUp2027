import { describe, expect, it } from "vitest";
import { askedDays } from "./Progress.jsx";

const lookup = (date) => ({ event: "tool_call", name: "get_forecast", input: { date } });

describe("progress", () => {
  it("lists each day asked for once, earliest first", () => {
    const steps = [lookup("2026-12-07"), lookup("2026-12-06"), lookup("2026-12-07"), { event: "tool_call", name: "get_past_errors", input: {} }];
    expect(askedDays(steps)).toEqual(["2026-12-06", "2026-12-07"]);
    expect(askedDays([])).toEqual([]);
  });
});
