// Runs in an AudioContext created at 24 kHz. Receives 16-bit PCM chunks and plays them
// from a ring buffer. A "clear" message drops everything queued (on barge-in); after a
// "drain" message it posts "drained" once everything queued has played.
// Posts the loudest played sample every ~43 ms while there is sound, so the page can
// show Forkcast speaking in step with what you hear.
const REPORT_BLOCKS = 8; // 8 × 128 samples at 24 kHz

class PlayerProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.buf = new Float32Array(24000 * 60); // 60 s of headroom
    this.read = 0;
    this.write = 0;
    this.peak = 0;
    this.lastSent = 0;
    this.blocks = 0;
    this.draining = false;
    this.port.onmessage = (e) => {
      if (e.data === "clear") { this.read = this.write = 0; return; }
      if (e.data === "drain") { this.draining = true; return; }
      const pcm = new Int16Array(e.data);
      for (let i = 0; i < pcm.length; i++) {
        this.buf[this.write] = pcm[i] / 0x8000;
        this.write = (this.write + 1) % this.buf.length;
      }
    };
  }
  process(_inputs, outputs) {
    const out = outputs[0][0];
    for (let i = 0; i < out.length; i++) {
      if (this.read === this.write) { out[i] = 0; continue; }
      out[i] = this.buf[this.read];
      this.read = (this.read + 1) % this.buf.length;
      const v = Math.abs(out[i]);
      if (v > this.peak) this.peak = v;
    }
    if (this.draining && this.read === this.write) {
      this.draining = false;
      this.port.postMessage("drained");
    }
    if (++this.blocks >= REPORT_BLOCKS) {
      if (this.peak > 0 || this.lastSent > 0) this.port.postMessage(this.peak);
      this.lastSent = this.peak;
      this.peak = 0;
      this.blocks = 0;
    }
    return true;
  }
}
registerProcessor("player", PlayerProcessor);
