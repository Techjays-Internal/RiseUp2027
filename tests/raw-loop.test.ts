import { expect, test } from "vitest";
import { loadConfig, parseConfig } from "../src/config.ts";
import { runLoop, type Message, type Reply } from "../src/raw-loop.ts";

const use = (name: string): Reply => ({ stop_reason: "tool_use", content: [{ type: "tool_use", id: "t1", name, input: {} }] });

test("feeds tool errors back to the model and finishes", async () => {
  let seen: Message[] = [];
  const replies: Reply[] = [use("boom"), { stop_reason: "end_turn", content: [{ type: "text", text: "ok" }] }];
  const out = await runLoop("go", async (m) => { seen = m; return replies.shift()!; }, { boom: async () => { throw new Error("nope"); } }, 5);
  expect(out).toEqual({ answer: "ok", steps: 2, stopped: "done" });
  expect(JSON.stringify(seen)).toContain('"is_error":true');
});

test("stops at the step limit", async () => {
  const out = await runLoop("go", async () => use("noop"), { noop: async () => "" }, 3);
  expect(out.stopped).toBe("max_steps");
});

test("config rejects a bad model string and unknown keys", () => {
  const good = loadConfig();
  expect(() => parseConfig(JSON.stringify({ ...good, model: "sonnet" }))).toThrow();
  expect(() => parseConfig(JSON.stringify({ ...good, extra: 1 }))).toThrow();
});
