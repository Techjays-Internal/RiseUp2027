import { expect, test } from "vitest";
import { redact } from "../src/trace.ts";

test("a 300-character typed title stays in the trace; key-shaped strings do not", () => {
  const title = "A".repeat(150) + "b".repeat(150);
  const line = JSON.stringify({ type: "tool_use", name: "mcp__browser__browser_type", input: { text: title } });
  expect(redact(line)).toContain(title);
  const base64ish = "QUJD".repeat(80); // long fuzz input made of base64 letters
  expect(redact(base64ish)).toBe(base64ish);
  for (const key of ["sk-ant-api03-abcdefGHIJ1234567890", "AIzaSyA1234567890abcdefghijklmnop", "ghp_abcdefghijklmnopqrstuvwxyz0123456789",
    "AKIAIOSFODNN7EXAMPLE", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"]) {
    expect(redact(`typed ${key} here`)).toBe("typed [redacted] here");
  }
  expect(redact("Authorization: Bearer abcdefghijklmnop0123456789")).toBe("Authorization: Bearer [redacted]");
});
