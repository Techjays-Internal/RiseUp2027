// Generated tests run under tests/repro/spec.sb (macOS): they may reach the app's port and no other local port.
import { spawn } from "node:child_process";
import { once } from "node:events";
import { rmSync, writeFileSync } from "node:fs";
import { mkdtempSync, realpathSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterAll, beforeAll, expect, test } from "vitest";
import { runSpec } from "../src/prover.ts";

// its own process: runSpec blocks this one while the spec runs
const other = spawn(process.execPath, ["-e",
  'const s = require("node:http").createServer((q, r) => r.end("other service")).listen(0, "127.0.0.1", () => console.log(s.address().port))']);
let port = 0;
const probe = "_sandbox-port-probe.spec.ts";
const control = "_sandbox-app-port.spec.ts";
beforeAll(async () => {
  port = Number(String((await once(other.stdout!, "data"))[0]).trim());
  // the request comes from the test runner itself, the process the sandbox wraps
  writeFileSync(join("tests/repro", control), `import { test, expect } from "@playwright/test";
test("app port", async ({ request }) => { expect((await request.get("http://localhost:3000/")).ok()).toBe(true); });
`);
  writeFileSync(join("tests/repro", probe), `import { test, expect } from "@playwright/test";
test("second port", async ({ request }) => { expect(await (await request.get("http://localhost:${port}/")).text()).toBe("other service"); });
`);
});
afterAll(() => { other.kill(); for (const f of [probe, control]) rmSync(join("tests/repro", f), { force: true }); });

test.runIf(process.platform === "darwin")("a spec under the sandbox reaches the app's port but not a second local port", () => {
  const out = realpathSync(mkdtempSync(join(tmpdir(), "probe-")));
  const app = runSpec(control, "none", join(out, "app"));
  const run = runSpec(probe, "none", join(out, "other"));
  rmSync(out, { recursive: true, force: true });
  expect(app).toEqual({ status: "passed", message: "" });
  // the second port is refused by the OS before any assertion
  console.log(run.message.split("\n").slice(0, 3).join("\n"));
  expect(run.status).toBe("failed");
  expect(run.message).toMatch(/EPERM|ECONNREFUSED|connect|not permitted/i);
  expect(run.message).not.toContain("other service");
}, 180_000);
