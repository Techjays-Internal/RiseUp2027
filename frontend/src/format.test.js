import { describe, expect, it } from "vitest";
import { longDate, scalePositions, seconds, signed } from "./format.js";

describe("format", () => {
  it("names the day without a time-zone shift", () => {
    expect(longDate("2026-11-21")).toMatch(/Saturday/);
    expect(longDate("2026-11-21")).toMatch(/21/);
  });

  it("writes a signed change, or says there is none", () => {
    expect(signed(0.84, "°C")).toBe("+0.8 °C");
    expect(signed(-0.6, "°C")).toBe("\u22120.6 °C");
    expect(signed(0.02, "mm")).toBe("no change");
  });

  it("centres the raw temperature and keeps markers on the scale", () => {
    expect(scalePositions(30, 30, "temp")).toEqual({ raw: 50, corrected: 50 });
    expect(scalePositions(30, 40, "temp").corrected).toBe(100);
    expect(scalePositions(0, 0, "rain").raw).toBe(0);
  });

  it("shows short steps in milliseconds and long ones in seconds", () => {
    expect(seconds(0.2)).toBe("0.2 ms");
    expect(seconds(141.6)).toBe("142 ms");
    expect(seconds(8079.2)).toBe("8.1 s");
    expect(seconds(22011)).toBe("22 s");
  });
});
