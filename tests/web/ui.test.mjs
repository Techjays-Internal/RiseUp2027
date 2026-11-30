// Run: node --test tests/web/*.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { detachSocket, isSilentMic, mealView, peakLevel } from "../../forkcast/web/ui.js";

const meal = {
  label: "lunch", eaten_at: "2026-12-05T12:40:00+05:30", kcal_low: 380, kcal_high: 700,
  confidence: "low",
  items: [{ food: "chicken biryani", grams: 300 }, { food: "raita", grams: 99.6 }],
};

test("meal view shows label, time, range and items", () => {
  const v = mealView(meal, () => "12:40");
  assert.equal(v.label, "lunch");
  assert.equal(v.time, "12:40");
  assert.equal(v.kcal, "380–700 kcal");
  assert.equal(v.items, "chicken biryani 300 g, raita 100 g");
});

test("meal view uses thousands separators and tolerates a meal without items", () => {
  const v = mealView({ ...meal, kcal_low: 1240, kcal_high: 1610, items: undefined }, () => "");
  assert.equal(v.kcal, "1,240–1,610 kcal");
  assert.equal(v.items, "");
});

test("low-confidence meals are flagged as estimates", () => {
  assert.equal(mealView(meal, () => "").estimate, true);
  assert.equal(mealView({ ...meal, confidence: "high" }, () => "").estimate, false);
  assert.equal(mealView({ ...meal, confidence: null }, () => "").estimate, false);
});

test("detaching a socket stops its late events from reaching the app", () => {
  const ws = { onopen() {}, onclose() {}, onerror() {}, onmessage() {} };
  detachSocket(ws);
  assert.equal(ws.onopen, null);
  assert.equal(ws.onclose, null);
  assert.equal(ws.onerror, null);
  assert.equal(ws.onmessage, null);
});

test("peak level is the loudest sample as a fraction of full scale", () => {
  assert.equal(peakLevel(new Int16Array([0, 0, 0]).buffer), 0);
  assert.equal(peakLevel(new Int16Array([100, -16384, 200]).buffer), 0.5);
  assert.equal(peakLevel(new Int16Array([-32768]).buffer), 1);
});

test("a mic that sends only digital silence counts as silent; a quiet room does not", () => {
  assert.equal(isSilentMic(0), true);
  assert.equal(isSilentMic(0.001), true);
  assert.equal(isSilentMic(0.01), false);
});
