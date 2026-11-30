import { readFileSync } from "node:fs";
import { expect, test } from "vitest";

test("every dependency is pinned to an exact version", () => {
  const pkg = JSON.parse(readFileSync("package.json", "utf8"));
  const versions = Object.values<string>({ ...pkg.dependencies, ...pkg.devDependencies });
  expect(versions.filter((v) => !/^\d+\.\d+\.\d+$/.test(v))).toEqual([]);
});
