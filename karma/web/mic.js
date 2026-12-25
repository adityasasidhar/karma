// Runs beside the page: turns the microphone into 16,000 samples a second, in pieces of 40 ms.
const RATE = 16000, SIZE = 640;

class Mic extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / RATE;
    this.sum = this.count = this.passed = this.filled = 0;
    this.out = new Int16Array(SIZE);
  }
  process([input]) {
    for (const sample of input[0] ?? []) {
      // Average whatever falls in each new sample. That also keeps high sounds from turning into noise.
      this.sum += sample;
      this.count++;
      this.passed++;
      if (this.passed < this.step) continue;
      this.passed -= this.step;
      this.out[this.filled++] = Math.max(-1, Math.min(1, this.sum / this.count)) * 32767;
      this.sum = this.count = 0;
      if (this.filled === SIZE) {
        this.port.postMessage(this.out.buffer, [this.out.buffer]);
        this.out = new Int16Array(SIZE);
        this.filled = 0;
      }
    }
    return true;
  }
}
registerProcessor("mic", Mic);
