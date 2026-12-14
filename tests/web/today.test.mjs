// Run: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { kcalText, levelPercent, profileFacts, waterView } from "../../forkcast/web/ui.js";

test("the calorie total is a range with thousands separators", () => {
  assert.equal(kcalText(380, 700), "380–700");
  assert.equal(kcalText(1240, 1610), "1,240–1,610");
  assert.equal(kcalText(0, 0), "0");
});

test("water shows progress towards the goal", () => {
  assert.deepEqual(waterView(750, 2000), {
    pct: 38, text: "750 of 2,000 ml", glasses: 3, label: "Water: 750 of 2,000 ml",
  });
});

test("water progress is capped at a full bar", () => {
  assert.equal(waterView(2600, 2000).pct, 100);
  assert.equal(waterView(2600, 2000).text, "2,600 of 2,000 ml");
});

test("missing water numbers fall back to nothing drunk and the default goal", () => {
  assert.equal(waterView(undefined, undefined).text, "0 of 2,000 ml");
  assert.equal(waterView(null, 0).pct, 0);
});

test("profile facts list only what the user has told Forkcast", () => {
  assert.deepEqual(
    profileFacts({ diet: "vegetarian", allergies: "peanuts", wake_time: "06:30", sleep_time: "22:30" }),
    [["Diet", "vegetarian"], ["Allergies", "peanuts"], ["Day", "06:30 to 22:30"]],
  );
  assert.deepEqual(profileFacts({ diet: null, allergies: "", wake_time: "07:00", sleep_time: "23:00" }),
    [["Day", "07:00 to 23:00"]]);
  assert.deepEqual(profileFacts(null), []);
});

test("the mic meter grows fast for quiet sounds and tops out at 100", () => {
  assert.equal(levelPercent(0), 0);
  assert.equal(levelPercent(0.25), 50);
  assert.equal(levelPercent(1), 100);
  assert.equal(levelPercent(4), 100);
});
