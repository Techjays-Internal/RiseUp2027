// The audio player worklet, run outside a browser with stand-ins for the worklet globals.
import { test } from "node:test";
import assert from "node:assert/strict";

let Player;
globalThis.AudioWorkletProcessor = class {
  constructor() { this.port = { sent: [], postMessage(m) { this.sent.push(m); } }; }
};
globalThis.registerProcessor = (_name, cls) => { Player = cls; };
await import("../../forkcast/web/player-worklet.js");

const block = () => [[new Float32Array(128)]];
const pcm = (n) => new Int16Array(n).fill(8000).buffer;

test("after a drain request the player says when everything queued has played", () => {
  const p = new Player();
  p.port.onmessage({ data: pcm(300) });   // about 2.3 blocks of sound
  p.port.onmessage({ data: "drain" });
  p.process([], block());
  p.process([], block());
  assert.ok(!p.port.sent.includes("drained"), "sound is still queued");
  p.process([], block());
  assert.equal(p.port.sent.filter((m) => m === "drained").length, 1);
  p.process([], block());
  assert.equal(p.port.sent.filter((m) => m === "drained").length, 1, "said once");
});

test("a drain request with nothing queued is answered at once", () => {
  const p = new Player();
  p.port.onmessage({ data: "drain" });
  p.process([], block());
  assert.deepEqual(p.port.sent, ["drained"]);
});
