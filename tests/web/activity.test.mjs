// Run: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import { activityLabel, refreshesToday, toolDoneLabel } from "../../forkcast/web/ui.js";

test("a nutrition lookup names the foods on the plate", () => {
  // lookup_nutrition takes items, not food: the old chip always said "Looking up food…".
  const args = { items: [
    { food: "chicken biryani", grams: 300, fallback_kcal_per_100g: 180 },
    { food: "raita", grams: 100, fallback_kcal_per_100g: 60 },
  ] };
  assert.equal(activityLabel("lookup_nutrition", args), "Looking up chicken biryani and raita…");
  assert.equal(
    activityLabel("lookup_nutrition", { items: [{ food: "rice" }] }),
    "Looking up rice…",
  );
});

test("a long plate is shortened", () => {
  const items = ["rice", "dal", "okra", "roti", "salad"].map((food) => ({ food }));
  assert.equal(activityLabel("lookup_nutrition", { items }), "Looking up rice, dal, okra and 2 more…");
});

test("a lookup with no readable items still says something", () => {
  assert.equal(activityLabel("lookup_nutrition", {}), "Looking up food…");
  assert.equal(activityLabel("lookup_nutrition", { items: "oops" }), "Looking up food…");
});

test("every tool has a label while it runs", () => {
  assert.equal(activityLabel("log_meal", { label: "lunch" }), "Logging lunch…");
  assert.equal(activityLabel("log_meal", {}), "Logging the meal…");
  assert.equal(activityLabel("update_meal", { meal_id: 3 }), "Updating the meal…");
  assert.equal(activityLabel("log_water", { ml: 250 }), "Logging 250 ml of water…");
  assert.equal(activityLabel("log_water", {}), "Logging water…");
  assert.equal(activityLabel("get_today_summary", {}), "Checking today…");
  assert.equal(activityLabel("remember", { text: "x", kind: "habit" }), "Noting that down…");
  assert.equal(activityLabel("forget", { memory_id: 1 }), "Forgetting that…");
  assert.equal(activityLabel("update_profile", { name: "Asha" }), "Updating your profile…");
  assert.equal(activityLabel("something_new", {}), null);
});

test("tool results get a short confirmation", () => {
  assert.equal(toolDoneLabel("log_meal", { meal_id: 4, duplicate: false, kcal_low: 1240, kcal_high: 1610 }),
    "Logged 1,240–1,610 kcal");
  assert.equal(toolDoneLabel("log_meal", { meal_id: 4, duplicate: true }), "Already logged");
  assert.equal(toolDoneLabel("update_meal", { updated: true }), "Meal updated");
  assert.equal(toolDoneLabel("log_water", { water_ml: 750 }), "Water logged");
  assert.equal(toolDoneLabel("remember", { id: 1 }), "Remembered");
  assert.equal(toolDoneLabel("forget", { deleted: true }), "Forgotten");
  assert.equal(toolDoneLabel("update_profile", {}), "Profile updated");
  assert.equal(toolDoneLabel("get_today_summary", {}), null);
});

test("a tool error gets no confirmation", () => {
  assert.equal(toolDoneLabel("log_meal", { logged: false, error: "Call lookup_nutrition first" }), null);
  assert.equal(toolDoneLabel("log_water", { error: "ml must be 50–2000" }), null);
  assert.equal(toolDoneLabel("log_meal", null), null);
});

test("tools that change the day or the profile refresh the Today panel", () => {
  for (const name of ["log_meal", "update_meal", "log_water", "remember", "forget", "update_profile"]) {
    assert.equal(refreshesToday(name), true, name);
  }
  assert.equal(refreshesToday("lookup_nutrition"), false);
  assert.equal(refreshesToday("get_today_summary"), false);
});
