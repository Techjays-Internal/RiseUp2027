import { expect, test } from "vitest";
import { z } from "zod";
import { loadConfig } from "../src/config.ts";
import { claudeArgs } from "../src/orchestrator.ts";
import { classify, unsafeReason } from "../src/prover.ts";
import { redact } from "../src/trace.ts";

test("redacts keys", () => {
  expect(redact("key sk-ant-abc123456789 end")).toBe("key [redacted] end");
});

test("the agent gets only safe browser tools and no built-ins", () => {
  const args = claudeArgs(loadConfig(), { prompt: "p", system: "s", schema: z.object({}) });
  expect(args[args.indexOf("--tools") + 1]).toBe("");
  expect(args[args.indexOf("--allowedTools") + 1]).not.toMatch(/run_code|evaluate|network|upload/);
});

test("a timeout is unproven; three assertion failures are proven", () => {
  const fail = { status: "failed" as const, message: "Error: expect(locator).toBeVisible() failed" };
  expect(classify([fail, fail, fail])).toBe("proven");
  expect(classify([fail, fail, { status: "timedOut", message: "Test timeout of 30000ms exceeded." }])).toBe("unproven");
  expect(classify([fail, fail, { status: "failed", message: "locator.click: Timeout 5000ms exceeded" }])).toBe("unproven");
  expect(classify([fail, { status: "passed", message: "" }, fail])).toBe("unproven");
});

test("rejects generated tests that reach outside the browser or skip", () => {
  const ok = 'import { test, expect } from "@playwright/test";\ntest("t", async () => { expect(1).toBe(2); });';
  expect(unsafeReason(ok)).toBeNull();
  expect(unsafeReason(`${ok}\nfor (const t of ["a", "b"]) {}\nconst [x] = [1];`)).toBeNull();
  const bypasses = ['Reflect.get(page, "x")', 'page.screenshot({ path: "x" })', 'page.context().browser()', 'page.goto("https://example.com")', 'page["constr" + "uctor"]', 'const p = pro\\u0063ess;', 'this.constructor'];
  // ordinary TypeScript that a text search used to refuse
  expect(unsafeReason(`${ok}\nconst errors: string[] = [];\nconst re = /[\\d,]*(a|[b])/;\n// a path in a comment\nconst s = 'input[type="date"]';`)).toBeNull();
  bypasses.push('const { "const" + "x": y } = this;', 'const { "constructor": c } = expect;', 'page.goto("//example.com")', 'import("node:fs")', 'export * from "node:fs";');
  for (const bad of ['import fs from "node:fs";', "const x = process.env;", 'await import("fs");', "test.skip();", ...bypasses]) {
    expect(unsafeReason(`${ok}\n${bad}`)).not.toBeNull();
  }
});
