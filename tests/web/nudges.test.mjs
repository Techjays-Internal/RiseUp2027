// Run: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { actionLabel, nudgeFollowUp, nudgeView, unseenNudges } from "../../forkcast/web/ui.js";

const water = {
  id: 12, kind: "water", text: "You're a little behind on water. A glass now?",
  actions: ["log_water", "not_now"], created_at: "2026-12-04T15:00:00",
};

test("a nudge becomes a titled card with labelled actions", () => {
  assert.deepEqual(nudgeView(water), {
    id: 12,
    title: "Water",
    text: "You're a little behind on water. A glass now?",
    actions: [{ action: "log_water", label: "Log a glass" }, { action: "not_now", label: "Not now" }],
  });
});

test("known nudge kinds get friendly titles; others a plain one", () => {
  assert.equal(nudgeView({ ...water, kind: "meal_gap" }).title, "Time to eat?");
  assert.equal(nudgeView({ ...water, kind: "after_meal" }).title, "How was that meal?");
  assert.equal(nudgeView({ ...water, kind: "something_else" }).title, "From Forkcast");
});

test("a nudge with no actions still has a card", () => {
  assert.deepEqual(nudgeView({ id: 1, kind: "water", text: "Hi" }).actions, []);
});

test("unknown actions are turned into readable button text", () => {
  assert.equal(actionLabel("dismiss"), "Not now");
  assert.equal(actionLabel("talk"), "Talk");
  assert.equal(actionLabel("felt_great"), "Felt great");
  assert.equal(actionLabel("ok"), "OK");
});

test("only nudges not shown before are new", () => {
  const seen = new Set([12]);
  const fresh = unseenNudges([water, { ...water, id: 13 }, { ...water, id: 14 }], seen);
  assert.deepEqual(fresh.map((n) => n.id), [13, 14]);
  assert.deepEqual(unseenNudges(undefined, seen), []);
});

test("the meal-gap nudge offers to tell Forkcast about the meal", () => {
  const mealGap = { id: 7, kind: "meal_gap", text: "It's been a while. Eaten anything?", actions: ["log_meal", "dismiss"] };
  assert.deepEqual(nudgeView(mealGap).actions, [
    { action: "log_meal", label: "Tell Forkcast" }, { action: "dismiss", label: "Not now" },
  ]);
  assert.equal(actionLabel("log_meal"), "Tell Forkcast");
});

test("telling Forkcast about a meal starts a voice session, or focuses the text box in one", () => {
  assert.equal(nudgeFollowUp("log_meal", false), "start");
  assert.equal(nudgeFollowUp("log_meal", true), "focus");
});

test("other nudge actions need nothing more after the reply", () => {
  for (const action of ["log_water", "dismiss", "not_now", "fine", "bloated", "tired"]) {
    for (const live of [true, false]) assert.equal(nudgeFollowUp(action, live), null, `${action} ${live}`);
  }
});
