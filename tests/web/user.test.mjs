// Run: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import * as ui from "../../forkcast/web/ui.js";
import {
  cleanName, dropUser, parseStoredUser, parseStoredUsers, registerError, rememberUser, validUser,
} from "../../forkcast/web/ui.js";

const ID = "u-0123456789abcdef01234567";
const ID2 = "u-fedcba9876543210fedcba98";

test("the client never makes up a user id from a name", () => {
  // Security review: a name-derived id let anyone claim another person's data.
  assert.equal(ui.userIdFromName, undefined);
  assert.equal(ui.makeUser, undefined);
});

test("a typed name is tidied before it goes to the server", () => {
  assert.equal(cleanName("  Ravi   Kumar "), "Ravi Kumar");
  assert.equal(cleanName("x".repeat(80)).length, 40);
  assert.equal(cleanName("   "), null);
  assert.equal(cleanName(undefined), null);
});

test("only a server-issued id is accepted", () => {
  assert.deepEqual(validUser({ id: ID, name: "Asha" }), { id: ID, name: "Asha" });
  assert.equal(validUser({ id: "asha", name: "Asha" }), null);   // a pre-fix, name-derived id
  assert.equal(validUser({ id: "u-123", name: "Asha" }), null);
  assert.equal(validUser({ id: `${ID}0`, name: "Asha" }), null);
  assert.equal(validUser({ id: ID, name: "" }), null);
  assert.equal(validUser({ id: ID }), null);
  assert.equal(validUser(null), null);
});

test("the stored current user is read back only when well formed", () => {
  assert.deepEqual(parseStoredUser(JSON.stringify({ id: ID, name: "Asha" })), { id: ID, name: "Asha" });
  assert.equal(parseStoredUser(null), null);
  assert.equal(parseStoredUser("not json"), null);
  assert.equal(parseStoredUser('{"id":"asha","name":"Asha"}'), null);
});

test("the users saved on this device are valid and distinct", () => {
  const stored = JSON.stringify([
    { id: ID, name: "Asha" }, { id: "asha", name: "Old" }, { id: ID, name: "Dup" }, { id: ID2, name: "Ravi" },
  ]);
  assert.deepEqual(parseStoredUsers(stored), [{ id: ID, name: "Asha" }, { id: ID2, name: "Ravi" }]);
  assert.deepEqual(parseStoredUsers(null), []);
  assert.deepEqual(parseStoredUsers('{"id":"x"}'), []);
  assert.deepEqual(parseStoredUsers("nope"), []);
});

test("remembering a user puts them first without duplicates", () => {
  const list = [{ id: ID, name: "Asha" }, { id: ID2, name: "Ravi" }];
  assert.deepEqual(rememberUser(list, { id: ID2, name: "Ravi K" }), [{ id: ID2, name: "Ravi K" }, { id: ID, name: "Asha" }]);
  assert.deepEqual(rememberUser([], { id: ID, name: "Asha" }), [{ id: ID, name: "Asha" }]);
  assert.deepEqual(list, [{ id: ID, name: "Asha" }, { id: ID2, name: "Ravi" }]);   // not changed in place
});

test("a user whose data was deleted is dropped from this device", () => {
  const list = [{ id: ID, name: "Asha" }, { id: ID2, name: "Ravi" }];
  assert.deepEqual(dropUser(list, ID), [{ id: ID2, name: "Ravi" }]);
  assert.deepEqual(dropUser(list, "u-000000000000000000000000"), list);
});

test("the saved list is capped", () => {
  const many = Array.from({ length: 15 }, (_, i) => ({ id: `u-${String(i).padStart(24, "0")}`, name: `P${i}` }));
  const next = rememberUser(many, { id: ID, name: "Asha" });
  assert.equal(next.length, 12);
  assert.equal(next[0].id, ID);
});

test("a failed sign-up says what went wrong instead of inventing an id", () => {
  assert.match(registerError(404), /can't add people yet/);
  assert.match(registerError(405), /can't add people yet/);
  assert.match(registerError(401), /access link/);
  assert.match(registerError(400), /name/);
  assert.match(registerError(422), /name/);
  assert.match(registerError(null), /Couldn't reach/);
  assert.match(registerError(500), /error 500/);
});
