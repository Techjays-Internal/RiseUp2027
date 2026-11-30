import { spawnSync } from "node:child_process";

const BUGS = [1, 2, 5, 7, 8];

// A broken server or a typo also exits non-zero, so a "fail" only counts if a test ran and failed.
function oracle(id: number, bugs: string): "passed" | "failed" | "error" {
  const run = spawnSync(
    "npx", ["playwright", "test", "--config", "golden/playwright.config.ts", `bug-${id}.spec`, "--reporter=json"],
    { env: { ...process.env, BUGS: bugs }, encoding: "utf8", maxBuffer: 20_000_000 },
  );
  try {
    const { stats, errors } = JSON.parse(run.stdout);
    if (errors.length) return "error";
    if (stats.unexpected > 0) return "failed";
    return stats.expected > 0 ? "passed" : "error";
  } catch {
    return "error";
  }
}

let ok = true;
console.log("bug | fails-with-bug | passes-without");
for (const id of BUGS) {
  const withBug = oracle(id, String(id));
  const without = oracle(id, "");
  ok &&= withBug === "failed" && without === "passed";
  console.log(`${id} | ${withBug === "failed" ? "yes" : `NO (${withBug})`} | ${without === "passed" ? "yes" : `NO (${without})`}`);
}
process.exit(ok ? 0 : 1);
