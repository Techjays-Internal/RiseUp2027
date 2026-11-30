import { expect, test } from "vitest";
import { judgeRun, LIMIT_MS, provenCount, runDir, timesMd, type Run } from "../scripts/demo-time.ts";

const ok = "# Proven bugs\n\n## Escape does not close the dialog\n\n1. Open.\n";
const run = (over: Partial<Run> = {}): Run => ({ n: 1, code: 0, ms: 200_000, dir: "/r/runs/2026-12-03T10-34-51-021Z-keyboard-kai", timedOut: false, ...over });

test("finds the run folder in hunt's success and failure output", () => {
  expect(runDir("{\n  run: '/a/runs/2026-12-03T10-34-51-021Z-keyboard-kai',\n  outcome: 'success',")).toBe("/a/runs/2026-12-03T10-34-51-021Z-keyboard-kai");
  expect(runDir("Hunt failed: boom\nrun: /a/runs/x-keyboard-kai\n")).toBe("/a/runs/x-keyboard-kai");
  expect(runDir("nothing here")).toBeNull();
});

test("counts proven bugs from report.md", () => {
  expect(provenCount(ok)).toBe(1);
  expect(provenCount("# Proven bugs\n\nNone.\n")).toBe(0);
});

test("passes a fast, clean run with a proven bug", () => {
  expect(judgeRun(run(), () => ok)).toEqual({ ok: true, proven: 1 });
});

test("fails a slow run, at exactly 6 minutes too", () => {
  expect(judgeRun(run({ ms: LIMIT_MS }), () => ok)).toMatchObject({ ok: false, reason: expect.stringMatching(/took 6m 00s/) });
  expect(judgeRun(run({ ms: 1000, timedOut: true, code: null }), () => ok).ok).toBe(false);
  expect(judgeRun(run({ ms: LIMIT_MS - 1 }), () => ok).ok).toBe(true);
});

test("fails a failed run, a missing report and a report with no proven bug", () => {
  expect(judgeRun(run({ code: 1 }), () => ok)).toMatchObject({ ok: false, reason: /code 1/ });
  expect(judgeRun(run({ dir: null }), () => ok)).toMatchObject({ ok: false, reason: /no run folder/ });
  expect(judgeRun(run(), () => null)).toMatchObject({ ok: false, reason: /no report.md/ });
  expect(judgeRun(run(), () => "# Proven bugs\n\nNone.\n")).toMatchObject({ ok: false, reason: /no proven bug/ });
});

test("times.md lists run ids and times, and says FAIL unless both runs pass", () => {
  const good = { run: run(), verdict: { ok: true as const, proven: 2 } };
  const md = timesMd([good, { ...good, run: run({ n: 2 }) }], "abc1234", "now");
  expect(md).toContain("`2026-12-03T10-34-51-021Z-keyboard-kai`");
  expect(md).toContain("3m 20s");
  expect(md).toContain("**PASS**");
  expect(timesMd([good], "abc1234", "now")).toContain("**FAIL**");
  expect(timesMd([good, { run: run({ n: 2, code: 1 }), verdict: { ok: false, reason: "exited with code 1" } }], "x", "now")).toContain("FAIL: exited with code 1");
});
