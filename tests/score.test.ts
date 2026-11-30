import { expect, test } from "vitest";
import { gate, scoreCase } from "../src/score.ts";

const bug = { expected_found: true, expected_bug: { seeded_id: 1 } };
const clean = { expected_found: false, expected_bug: null };

test("passes only when the expected bug is proven and nothing else is wrong", () => {
  expect(scoreCase(bug, [{ clean: true, bugs: [1] }], [], "success").pass).toBe(true);
  expect(scoreCase(bug, [], [], "success").why).toBe("missed 1");
  expect(scoreCase(bug, [{ clean: true, bugs: [1] }, { clean: false, bugs: [] }], [], "success").pass).toBe(false);
  expect(scoreCase(bug, [{ clean: true, bugs: [1] }], ["/api/tasks"], "success").pass).toBe(false);
  expect(scoreCase(clean, [], [], "success").pass).toBe(true);
  expect(scoreCase(clean, [{ clean: true, bugs: [] }], [], "success").pass).toBe(false);
  expect(scoreCase(clean, [], [], "step_limit").why).toBe("hunt did not finish (step_limit)");
});

test("the gate passes only with recall of at least 4 of 5, no wrong test and every hunt finished", () => {
  const good = { found: 4, expected: 5, wrongTests: 0, unfinished: [] as string[] };
  expect(gate(good)).toEqual([]);
  expect(gate({ ...good, found: 5 })).toEqual([]);
  expect(gate({ ...good, found: 3 })).toEqual(["recall 3 of 5, needs at least 4"]);
  expect(gate({ ...good, wrongTests: 1 })).toEqual(["1 wrong proven test(s), needs 0"]);
  expect(gate({ ...good, unfinished: ["w1-clean-2"] })).toEqual(["hunts not finished: w1-clean-2"]);
  expect(gate({ found: 0, expected: 5, wrongTests: 2, unfinished: ["a", "b"] })).toHaveLength(3);
});
