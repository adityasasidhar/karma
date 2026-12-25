// Live mode: the screen, the microphone and the speaker. karma/live.py decides who speaks when.
import { ICONS, PETAL, S, after, build, depends, flip, h, icon, micTrouble, notice, pill, replace, t } from "/app.js";

const $ = (id) => document.getElementById(id);
const box = $("live");
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const SILENCE = new ArrayBuffer(1280);
const BANDS = [90, 280, 560, 1000, 1800, 3200, 6000]; // one band of the voice for each petal
const PLACES = [0, 3, 1, 4, 2, 5]; // so neighbours don't move together
const middle = (part) => { const at = part.getBoundingClientRect(); return [at.left + at.width / 2, at.top + at.height / 2]; };

/* ---------- what Karma says ---------- */

class Speaker {
  constructor(rate, onspoken) {
    this.sound = new AudioContext({ sampleRate: rate });
    this.rate = rate;
    this.onspoken = onspoken;
    this.volume = this.sound.createGain();
    this.meter = this.sound.createAnalyser();
    this.meter.fftSize = 512;
    this.meter.smoothingTimeConstant = 0.6;
    this.volume.connect(this.meter).connect(this.sound.destination);
    this.turn = this.over = 0; // the reply being played, and the newest one that was cut
    this.pieces = [];
    this.lines = [];
    this.until = 0;
    this.speaking = false; // from the first sound of a reply to its last, even if the next piece is late
    this.lead = 0.1; // seconds to keep in hand, more once the connection turned out to be slow
  }
  get now() { return this.sound.currentTime; }
  line(turn, text) { if (turn > this.over) this.next = text; }
  play(turn, samples) {
    if (turn <= this.over || !samples.length) return;
    if (turn !== this.turn) { this.turn = turn; this.pieces = []; this.lines = []; this.heard = 0; this.ending = false; this.speaking = true; }
    const buffer = this.sound.createBuffer(1, samples.length, this.rate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < samples.length; i++) data[i] = samples[i] / 32768;
    const source = this.sound.createBufferSource();
    source.buffer = buffer;
    source.connect(this.volume);
    const late = this.until <= this.now;
    if (late && this.heard && this.next === undefined) this.lead = Math.min(0.8, this.lead + 0.3); // it ran dry in the middle of a sentence
    const start = late ? this.now + this.lead : this.until;
    this.until = start + buffer.duration;
    source.start(start);
    const piece = { source, start, length: buffer.duration, turn };
    this.pieces.push(piece);
    if (this.next !== undefined) { this.lines.push({ text: this.next, start, end: start }); this.next = undefined; }
    if (this.lines.length) this.lines.at(-1).end = this.until;
    source.onended = () => {
      if (piece.turn !== this.turn || !this.pieces.includes(piece)) return;
      this.pieces.splice(this.pieces.indexOf(piece), 1);
      this.heard += piece.length;
      this.check();
    };
  }
  end(turn) {
    if (turn !== this.turn || turn <= this.over) return;
    this.ending = true;
    this.check();
  }
  check() {
    if (!this.ending || this.pieces.length) return;
    this.ending = this.speaking = false;
    this.onspoken(this.turn);
  }
  duck(on) { this.volume.gain.setTargetAtTime(on ? 0.25 : 1, this.now, 0.05); }
  /** Stop at once, and say how many seconds were really heard. */
  cut(turn) {
    this.over = Math.max(this.over, turn);
    this.next = undefined;
    if (turn !== this.turn) return 0;
    const heard = this.pieces.reduce((sum, p) => sum + Math.max(0, Math.min(p.length, this.now - p.start)), this.heard);
    const old = this.pieces;
    this.pieces = [];
    this.ending = this.speaking = false;
    this.volume.gain.cancelScheduledValues(this.now);
    this.volume.gain.setTargetAtTime(0, this.now, 0.015); // a short fade, since a sudden stop clicks
    setTimeout(() => { for (const p of old) p.source.stop(); }, 70);
    this.until = this.now + 0.09;
    this.volume.gain.setValueAtTime(1, this.now + 0.09);
    return heard;
  }
  /** The sentence being spoken, and how far into it we are. */
  caption() {
    const line = this.lines.findLast((l) => l.start <= this.now);
    return line && { text: line.text, share: (this.now - line.start) / Math.max(0.3, line.end - line.start) };
  }
  chime(...notes) {
    notes.forEach((note, i) => {
      const at = this.now + 0.02 + i * 0.11, tone = this.sound.createOscillator(), level = this.sound.createGain();
      tone.frequency.value = note;
      level.gain.setValueAtTime(0, at);
      level.gain.linearRampToValueAtTime(0.07, at + 0.02);
      level.gain.exponentialRampToValueAtTime(0.0001, at + 0.35);
      tone.connect(level).connect(this.sound.destination);
      tone.start(at);
      tone.stop(at + 0.4);
    });
  }
}

/* ---------- one conversation ---------- */

class Conversation {
  constructor() {
    this.state = "connecting";
    this.mic = true; // whether sound goes out
    this.voice = {};
    this.level = Array(6).fill(0);
    this.draw();
    box.showModal();
    this.frame = requestAnimationFrame(() => this.move());
    this.start();
  }

  async start() {
    try {
      this.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
    } catch (error) {
      return this.end(micTrouble(error, "talk"));
    }
    if (this.over) return this.stream.getTracks().forEach((t) => t.stop());
    try {
      this.input = new AudioContext();
      await this.input.audioWorklet.addModule("/mic.js");
      if (this.over) return;
      const source = this.input.createMediaStreamSource(this.stream), worklet = new AudioWorkletNode(this.input, "mic");
      this.meter = this.input.createAnalyser();
      this.meter.fftSize = 1024;
      this.meter.smoothingTimeConstant = 0.6;
      source.connect(this.meter);
      source.connect(worklet).connect(this.input.destination); // it plays nothing, but unconnected nodes may not run
      worklet.port.onmessage = (e) => { if (this.mic) this.send(e.data); };
    } catch {
      return this.end(t("Live mode doesn't work in this browser. Try Chrome or Edge."));
    }
    this.stream.getTracks()[0].onended = () => this.end(t("The microphone was unplugged or blocked."));
    this.socket = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/api/live`);
    this.socket.binaryType = "arraybuffer";
    this.socket.onmessage = (e) => (typeof e.data === "string" ? this.on(JSON.parse(e.data)) : this.hear(e.data));
    this.socket.onclose = () => this.end(this.over ? "" : t("Live mode stopped. Karma may not be running."));
  }

  send(message) {
    if (this.socket?.readyState !== WebSocket.OPEN) return;
    this.socket.send(message instanceof ArrayBuffer ? message : JSON.stringify(message));
  }

  hear(data) {
    this.speaker?.play(new DataView(data).getUint32(0), new Int16Array(data.slice(4)));
  }

  on(m) {
    switch (m.type) {
      case "hello":
        this.voice = m.voice;
        this.choices = m;
        this.speaker = new Speaker(m.rate, (turn) => this.send({ type: "spoken", turn }));
        this.speaker.chime(523, 784);
        this.set("listening");
        if (this.voice.hold) this.listen(false, true);
        this.drawSettings();
        break;
      case "you": this.words(m.text, !m.final); break;
      case "thinking": this.waiting = true; break;
      case "listening": this.waiting = false; if (!this.speaker.pieces.length) this.speaker.speaking = false; break;
      case "line": this.speaker.line(m.turn, m.text); break;
      case "end": this.speaker.end(m.turn); break;
      case "duck": this.speaker.duck(m.on); break;
      case "cut": this.send({ type: "stopped", turn: m.turn, at: this.speaker.cut(m.turn) }); this.said.classList.add("cut"); this.waiting = false; break;
      case "card": this.card = m.id; this.drawCard(); break;
      case "mic": if (!this.voice.hold) { this.listen(m.on, true); this.tell(m.text); } break;
      case "voice": this.voice = m.voice; this.drawSettings(); break;
      case "notice": this.waiting = false; this.tell(m.text); break;
      case "bye": this.end(m.text); break;
    }
  }

  /** Turn the microphone on or off. Off means nothing leaves this page. */
  listen(on, quiet = false) {
    if (on === this.mic && !quiet) return;
    if (!on && this.mic) for (let i = 0; i < 18; i++) this.send(SILENCE); // so Karma can tell that you finished
    this.mic = on;
    this.send({ type: "mic", on });
    this.tell("");
    this.drawMic();
  }

  /** Say goodbye, and leave a reason if there is one. */
  end(why = "") {
    if (this.over) return;
    this.over = true;
    cancelAnimationFrame(this.frame);
    this.stream?.getTracks().forEach((t) => t.stop());
    this.input?.close();
    this.socket?.close();
    if (this.speaker) {
      this.speaker.cut(this.speaker.turn);
      this.speaker.chime(784, 523);
      setTimeout(() => this.speaker.sound.close(), 800);
    }
    box.close();
    box.replaceChildren();
    now = null;
    notice(why);
    $("talk").focus();
  }

  /* ---------- drawing ---------- */

  draw() {
    this.petals = [...Array(6)].map(() => h("path", { d: PETAL, "stroke-linejoin": "round" }));
    this.flower = h("button", { type: "button", id: "live-flower", "aria-label": t("Stop Karma speaking"), onclick: () => this.send({ type: "cut" }) },
      h("svg", { viewBox: "0 0 200 200", "aria-hidden": "true" }, this.petals));
    this.label = h("span", { role: "status" });
    this.you = h("p", { class: "you" });
    this.said = h("p", { class: "said" });
    this.talk = h("div", { id: "live-words" }, this.you, this.said);
    this.place = h("div", { id: "live-card" });
    this.micButton = h("button", { type: "button", id: "live-mic" });
    this.micButton.onclick = () => { if (!this.voice.hold) this.listen(!this.mic); };
    this.micButton.onpointerdown = (e) => { if (this.voice.hold) { this.micButton.setPointerCapture(e.pointerId); this.hold(true); } };
    this.micButton.onpointerup = this.micButton.onpointercancel = () => { if (this.voice.hold) this.hold(false); };
    this.settings = h("div", { id: "live-settings", hidden: true });
    this.gear = h("button", { type: "button", class: "icon", "aria-label": t("Voice settings"), "aria-expanded": "false", onclick: () => this.toggleSettings() }, icon(ICONS.sliders, 22, { "stroke-width": 1.8 }));
    box.replaceChildren(
      h("header", {}, this.gear, this.label, h("span", {})),
      this.settings,
      h("div", { id: "live-stage" }, this.flower, this.talk, this.place),
      h("footer", {}, this.micButton, h("button", { type: "button", id: "live-end", "aria-label": t("End live mode"), onclick: () => this.end() }, icon(ICONS.cross, 22, { "stroke-width": 2.4 }))));
    this.drawMic();
  }
  drawMic() {
    const hold = this.voice.hold;
    this.micButton.replaceChildren(icon(this.mic || hold ? ICONS.mic : ICONS.mute, 24, { "stroke-width": 1.9 }), ...(hold ? [h("span", {}, this.mic ? t("Let go when you're done") : t("Hold to talk"))] : []));
    this.micButton.classList.toggle("off", !this.mic && !hold);
    this.micButton.classList.toggle("held", !!hold && this.mic);
    this.micButton.setAttribute("aria-label", hold ? t("Hold to talk") : this.mic ? t("Turn the mic off") : t("Turn the mic on"));
    this.micButton.setAttribute("aria-pressed", String(this.mic));
  }
  hold(on) {
    if (on === this.mic) return;
    if (on && this.speaker?.speaking) this.send({ type: "cut" });
    this.listen(on);
  }
  set(state) {
    if (state === this.state && this.label.textContent) return;
    this.state = state;
    this.label.textContent = t({ connecting: "Connecting", listening: "Listening", thinking: "Thinking", speaking: "Speaking", off: this.voice.hold ? "Hold to talk" : "Mic off" }[state]);
    box.dataset.state = state;
    this.flower.disabled = state !== "speaking";
  }
  words(text, still) {
    this.you.textContent = text;
    this.you.classList.toggle("still", still);
    this.said.replaceChildren();
    this.shown = "";
  }
  tell(text) {
    if (!text) return;
    this.said.textContent = text;
    this.said.className = "said quiet";
    this.shown = "";
  }
  drawCaption() {
    const line = this.speaker?.speaking && this.speaker.caption();
    if (!line) return;
    if (line.text !== this.shown) {
      this.shown = line.text;
      this.said.className = "said";
      this.said.replaceChildren(...line.text.split(/(?<=\s)/).map((word) => h("span", {}, word)));
    }
    let letters = line.share * line.text.length + 3;
    for (const word of this.said.children) { word.classList.toggle("on", letters > 0); letters -= word.textContent.length; }
  }
  drawCard() {
    const m = this.card && S?.messages.find((x) => x.id === this.card);
    const mark = m ? JSON.stringify(depends(m)) : "";
    if (mark === this.cardMark) return;
    this.cardMark = mark;
    const card = m && build(m), old = this.place.firstChild;
    if (card && old && this.cardOf === m.id) replace(old, card); // the same card, so it glides to its new shape
    else this.place.replaceChildren(...(card ? [card] : []));
    this.cardOf = m?.id;
    if (box.classList.contains("with-card") === !!card) return;
    const parts = [this.flower, this.talk], was = parts.map(middle);
    box.classList.toggle("with-card", !!card);
    if (!calm.matches) parts.forEach((part, i) => { // the flower and the words make room, or take it back
      const [x, y] = middle(part);
      part.animate({ transform: [`translate(${was[i][0] - x}px, ${was[i][1] - y}px)`, "none"] }, { duration: 420, easing: "cubic-bezier(.3, .9, .4, 1)" });
    });
  }
  toggleSettings(open = this.settings.hidden) {
    this.settings.hidden = !open;
    this.gear.setAttribute("aria-expanded", String(open));
    if (open) this.settings.querySelector("button")?.focus();
  }
  drawSettings() {
    if (!this.choices) return;
    const { voices, languages, speeds } = this.choices;
    const change = (what) => { Object.assign(this.voice, what); this.send({ type: "voice", ...what }); this.drawSettings(); };
    const pick = (label, key, all) => h("div", { role: "group", "aria-label": t(label) }, h("h2", {}, t(label)),
      h("div", { class: "row" }, all.map(([value, text]) => pill(t(text), () => change({ [key]: value }), this.voice[key] === value, { "aria-pressed": String(this.voice[key] === value) }))));
    const language = h("select", { class: "field", onchange: (e) => change({ language: e.target.value }) }, Object.entries(languages).map(([value, text]) => h("option", { value }, value === "auto" ? t(text) : text)));
    language.value = this.voice.language;
    const hold = flip(t("Hold a button to talk"), this.voice.hold, (e) => { change({ hold: e.target.checked }); this.listen(!e.target.checked, true); });
    this.settings.replaceChildren(h("div", { class: "card pad" },
      pick("Voice", "name", Object.entries(voices)),
      pick("Speed", "speed", speeds.map((s) => [s, s[0].toUpperCase() + s.slice(1)])),
      h("label", { class: "stack" }, h("h2", {}, t("You speak")), language),
      h("label", { class: "pick" }, h("span", {}, t("Hold a button to talk"), h("span", { class: "mut" }, t("For noisy places"))), hold),
      h("div", { class: "row" }, pill(t("Done"), () => { this.toggleSettings(false); this.gear.focus(); }, true))));
  }

  /** One frame: petals follow whoever is speaking, and light up one after another while Karma thinks. */
  move() {
    this.frame = requestAnimationFrame(() => this.move());
    const talking = this.speaker?.speaking && this.speaker.lines[0]?.start <= this.speaker.now;
    if (talking) this.waiting = false;
    if (this.speaker) this.set(talking ? "speaking" : this.waiting ? "thinking" : this.mic ? "listening" : "off");
    const meter = talking ? this.speaker.meter : this.state === "listening" ? this.meter : null;
    const rate = talking ? this.speaker.rate : this.input?.sampleRate;
    if (meter) meter.getByteFrequencyData(this.bins ??= new Uint8Array(512));
    const t = performance.now() / 1000;
    this.petals.forEach((petal, k) => {
      let want = 0;
      if (meter) {
        const per = rate / meter.fftSize, from = Math.floor(BANDS[PLACES[k]] / per), to = Math.max(from + 1, Math.ceil(BANDS[PLACES[k] + 1] / per));
        for (let i = from; i < to; i++) want += this.bins[i];
        want = Math.max(0, Math.min(1, (want / (to - from) / 255 - 0.25) * 1.7));
      }
      this.level[k] += (want - this.level[k]) * (want > this.level[k] ? 0.45 : 0.14);
      const level = this.level[k], breath = Math.sin(t * 1.6 + k * 0.5) * 0.012;
      let size, light;
      if (this.state === "speaking") [size, light] = [0.8 + level * 0.32, 0.72 + level * 0.28];
      else if (this.state === "listening") [size, light] = [0.8 + breath + level * 0.26, 0.1 + level * 0.8];
      else if (this.state === "thinking") { const turn = (t * 1.1 - k / 6) % 1; [size, light] = [0.8, 0.12 + 0.75 * Math.max(0, 1 - (turn < 0 ? turn + 1 : turn) * 2.2)]; }
      else [size, light] = [0.62, 0.08];
      if (calm.matches) size = this.state === "off" || this.state === "connecting" ? 0.62 : 0.85;
      this.petals.size ??= Array(6).fill(0.5);
      this.petals.size[k] += (size - this.petals.size[k]) * 0.25;
      petal.setAttribute("transform", `rotate(${k * 60} 100 100) translate(100 100) scale(${this.petals.size[k].toFixed(3)}) translate(-100 -100)`);
      petal.setAttribute("fill-opacity", light.toFixed(3));
    });
    this.drawCaption();
  }
}

/* ---------- opening it ---------- */

let now = null;
$("talk").onclick = () => { now ??= new Conversation(); };
after.push(() => now?.drawCard());
box.addEventListener("cancel", (e) => { // the Esc key
  e.preventDefault();
  if (now && !now.settings.hidden) { now.toggleSettings(false); now.gear.focus(); } else now?.end();
});
const typing = (e) => e.target.closest?.("input, select, textarea, button:not(#live-mic, #live-flower)");
box.addEventListener("keydown", (e) => {
  if (e.key !== " " || !now || typing(e)) return;
  e.preventDefault();
  if (e.repeat) return;
  if (now.voice.hold) now.hold(true); else now.listen(!now.mic);
});
box.addEventListener("keyup", (e) => {
  if (e.key !== " " || !now || typing(e)) return;
  e.preventDefault(); // or the focused button is pressed as well
  if (now.voice.hold) now.hold(false);
});
