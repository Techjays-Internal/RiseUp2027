// Run: node --test "tests/web/*.test.mjs"
import { test } from "node:test";
import assert from "node:assert/strict";
import * as ui from "../../forkcast/web/ui.js";
import {
  apiHeaders, attemptAfter, closeAction, helloMessage, readyText, reconnectDelay, statusText, takeToken, wsUrl,
} from "../../forkcast/web/ui.js";

const ID = "u-0123456789abcdef01234567";

test("a token in the page URL is taken out and the rest of the URL kept", () => {
  assert.deepEqual(takeToken("https://fc.example/?token=s3cret&x=1#top"), {
    token: "s3cret", url: "https://fc.example/?x=1#top",
  });
  assert.deepEqual(takeToken("http://localhost:8000/?token=abc"), {
    token: "abc", url: "http://localhost:8000/",
  });
});

test("a page URL without a token is left alone", () => {
  assert.deepEqual(takeToken("http://localhost:8000/?x=1"), { token: null, url: null });
});

test("an empty token is still removed from the address bar but not kept", () => {
  assert.deepEqual(takeToken("http://localhost:8000/?token="), { token: null, url: "http://localhost:8000/" });
});

test("no helper puts the user or token in a URL any more", () => {
  // Security review: URLs end up in server access logs, and the user id is a bearer id.
  assert.equal(ui.apiUrl, undefined);
  assert.equal(ui.authHeaders, undefined);
});

test("REST calls send the user and the token as headers", () => {
  assert.deepEqual(apiHeaders({ user: ID, token: "t0k" }), { "X-Forkcast-User": ID, "X-Forkcast-Token": "t0k" });
  assert.deepEqual(apiHeaders({ user: ID, token: null }), { "X-Forkcast-User": ID });
  assert.deepEqual(apiHeaders({ user: ID, token: "", json: true }), {
    "X-Forkcast-User": ID, "Content-Type": "application/json",
  });
});

test("creating a user sends only the token", () => {
  assert.deepEqual(apiHeaders({ token: "t0k", json: true }), {
    "X-Forkcast-Token": "t0k", "Content-Type": "application/json",
  });
  assert.deepEqual(apiHeaders({}), {});
});

test("the live socket URL is plain, with no query string", () => {
  assert.equal(wsUrl({ protocol: "http:", host: "localhost:8000" }), "ws://localhost:8000/ws/live");
  assert.equal(wsUrl({ protocol: "https:", host: "fc.example" }), "wss://fc.example/ws/live");
});

test("the first socket message says who is talking, with the token and resume flag", () => {
  assert.deepEqual(helloMessage({ user: ID, token: "t0k", resume: true }), {
    type: "hello", user: ID, token: "t0k", resume: true,
  });
  assert.deepEqual(helloMessage({ user: ID, token: "", resume: false }), {
    type: "hello", user: ID, token: null, resume: false,
  });
  assert.deepEqual(helloMessage({ user: ID }), { type: "hello", user: ID, token: null, resume: false });
});

test("reconnects back off 1 s, 2 s, 4 s and then give up", () => {
  assert.equal(reconnectDelay(1), 1000);
  assert.equal(reconnectDelay(2), 2000);
  assert.equal(reconnectDelay(3), 4000);
  assert.equal(reconnectDelay(4), null);
});

test("a dropped connection (1006) of a live session is retried with backoff", () => {
  assert.deepEqual(closeAction({ code: 1006, attempt: 0, everLive: true }), { action: "retry", attempt: 1, delay: 1000 });
  assert.deepEqual(closeAction({ code: 1006, attempt: 2, everLive: true }), { action: "retry", attempt: 3, delay: 4000 });
});

test("a normal server close (1000) of a live session is retried, so a long talk can resume", () => {
  assert.deepEqual(closeAction({ code: 1000, attempt: 0, everLive: true }), { action: "retry", attempt: 1, delay: 1000 });
});

test("a model error close (1011) is never retried: the error shows and the session stops", () => {
  for (const attempt of [0, 1, 2, 3]) {
    for (const everLive of [true, false]) {
      assert.deepEqual(closeAction({ code: 1011, attempt, everLive }), { action: "failed" });
    }
  }
});

test("a refused session (policy close 1008) is never retried", () => {
  assert.deepEqual(closeAction({ code: 1008, attempt: 0, everLive: true }), { action: "refused" });
  assert.deepEqual(closeAction({ code: 1008, attempt: 0, everLive: false }), { action: "refused" });
});

test("after three tries Forkcast gives up instead of retrying again", () => {
  assert.deepEqual(closeAction({ code: 1006, attempt: 3, everLive: true }), { action: "gave_up" });
  assert.deepEqual(closeAction({ code: 1000, attempt: 3, everLive: true }), { action: "gave_up" });
});

test("a session the user stopped, or that never went live, is not retried", () => {
  assert.deepEqual(closeAction({ code: 1006, attempt: 0, everLive: true, userStopped: true }), { action: "ended" });
  assert.deepEqual(closeAction({ code: 1000, attempt: 0, everLive: false, opened: true }), { action: "ended" });
  assert.deepEqual(closeAction({ code: 1006, attempt: 0, everLive: false, opened: false }), { action: "unreachable" });
});

test("the retry counter resets on the model's first audio or words, not on ready", () => {
  assert.equal(attemptAfter({ type: "ready", name: "Asha", resumed: true }, 2), 2);
  assert.equal(attemptAfter({ type: "audio", data: "AAAA" }, 2), 0);
  assert.equal(attemptAfter({ type: "transcript", role: "agent", text: "Hi", final: false }, 2), 0);
});

test("the user's own words, tool events and errors leave the retry counter alone", () => {
  for (const msg of [
    { type: "transcript", role: "user", text: "hello", final: true },
    { type: "tool_call", name: "log_meal", args: {} },
    { type: "tool", name: "log_meal", response: {} },
    { type: "error", message: "Sorry, Forkcast hit a problem. Please try again." },
    { type: "turn_complete" },
  ]) {
    assert.equal(attemptAfter(msg, 1), 1, msg.type);
  }
});

test("a model that fails right after ready stops after three tries instead of looping", () => {
  // The old loop: ready, error, close; ready reset the counter, so it never ran out.
  for (const code of [1000, 1006]) {
    let attempt = 0;
    let tries = 0;
    for (let i = 0; i < 20; i++) {
      attempt = attemptAfter({ type: "ready", resumed: i > 0 }, attempt);
      attempt = attemptAfter({ type: "error", message: "boom" }, attempt);
      const next = closeAction({ code, attempt, everLive: true });
      if (next.action !== "retry") { assert.equal(next.action, "gave_up"); break; }
      attempt = next.attempt;
      tries++;
    }
    assert.equal(tries, 3, `close ${code}`);
  }
});

test("status text names the state and the reconnect try", () => {
  assert.equal(statusText("idle"), "Ready");
  assert.equal(statusText("connecting"), "Connecting…");
  assert.equal(statusText("live"), "Live");
  assert.equal(statusText("reconnecting", 2), "Reconnecting 2 of 3…");
  assert.equal(statusText("error"), "Error");
});

test("the ready message greets the user by name, or picks up after a drop", () => {
  assert.equal(readyText({ name: "Asha", resumed: false }, "asha"), "Forkcast is saying hi to Asha");
  assert.equal(readyText({ name: null, resumed: false }, "Ravi"), "Forkcast is saying hi to Ravi");
  assert.equal(readyText({ name: null, resumed: false }, null), "Forkcast is saying hi");
  assert.equal(readyText({ name: "Asha", resumed: true }, "Asha"), "Reconnected. Forkcast starts a fresh conversation but still knows your notes and today's log.");
});

test("a session that reached its time or cost limit is not retried", () => {
  for (const everLive of [true, false]) {
    assert.deepEqual(closeAction({ code: 4001, attempt: 0, everLive }), { action: "limit" });
  }
});

test("only a limit close lets Forkcast's queued goodbye finish playing", () => {
  assert.equal(ui.playsOutOnClose("limit"), true);
  for (const action of ["retry", "refused", "failed", "gave_up", "unreachable", "ended"]) {
    assert.equal(ui.playsOutOnClose(action), false, action);
  }
});
