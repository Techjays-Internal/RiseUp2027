// Run: node --test tests/web/
import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeTranscript } from "../../forkcast/web/transcript.js";

test("partial fragments are appended", () => {
  let line = "";
  line = mergeTranscript(line, { text: "Hello there, happy ", final: false });
  line = mergeTranscript(line, { text: "to help", final: false });
  assert.equal(line, "Hello there, happy to help");
});

test("the final message replaces the fragments instead of repeating them", () => {
  // Gemini Live via ADK sends fragments, then the whole sentence again with final=true.
  let line = "";
  for (const t of ["Hello there, happy ", "to help", " you!"]) {
    line = mergeTranscript(line, { text: t, final: false });
  }
  line = mergeTranscript(line, { text: "Hello there, happy to help you!", final: true });
  assert.equal(line, "Hello there, happy to help you!");
});

test("a final message with no fragments before it is kept", () => {
  assert.equal(mergeTranscript("", { text: "yes please", final: true }), "yes please");
});
