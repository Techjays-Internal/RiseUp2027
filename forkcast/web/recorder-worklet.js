// Runs in an AudioContext created at 16 kHz, so input is already 16 kHz mono float.
// Converts to 16-bit PCM and posts ~100 ms chunks to the main thread.
class RecorderProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.chunk = new Int16Array(1600);
    this.pos = 0;
  }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    for (let i = 0; i < ch.length; i++) {
      const s = Math.max(-1, Math.min(1, ch[i]));
      this.chunk[this.pos++] = s < 0 ? s * 0x8000 : s * 0x7fff;
      if (this.pos === this.chunk.length) {
        this.port.postMessage(this.chunk.buffer, [this.chunk.buffer]);
        this.chunk = new Int16Array(1600);
        this.pos = 0;
      }
    }
    return true;
  }
}
registerProcessor("recorder", RecorderProcessor);
