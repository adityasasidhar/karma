const $ = (id) => document.getElementById(id);
const thread = $("thread");
export const PETAL = "M100 97C74 50 71 26 100 4C129 26 126 50 100 97Z";
export let S = null; // what the laptop last told us
export const after = []; // run after each redraw
let offline = false, misses = 0; // how often in a row the laptop didn't answer
const ui = { first: "", typing: false, view: "chat", failed: 0, open: {}, editing: {}, lines: {}, sent: {}, picked: null, browse: null, adding: null, notice: "", connect: {}, find: {}, given: {}, signing: false, allDone: false };

/* ---------- words ---------- */

// The English sentence is the key, as it is on the laptop. What a language's table lacks stays English.
let table = {}, lang = "en";
export const t = (english, values = {}) => (table[english] ?? english).replace(/\{(\w+)\}/g, (gap, name) => values[name] ?? gap);
const locale = () => lang === "en" ? [] : `${lang}-IN`; // for dates and times

/* ---------- building blocks ---------- */

export function h(tag, props = {}, ...children) {
  const svg = ["svg", "path", "circle", "g", "rect"].includes(tag);
  const el = svg ? document.createElementNS("http://www.w3.org/2000/svg", tag) : document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) el.addEventListener(key.slice(2), value);
    else if (key === "value" || key === "checked") el[key] = value;
    else el.setAttribute(key, value === true ? "" : value);
  }
  el.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
  return el;
}
export const icon = (d, size = 20, extra = {}) =>
  h("svg", { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", ...extra }, h("path", { d }));
export const ICONS = {
  wave: "M4 10v4M8 6v12M12 3v18M16 7v10M20 10v4",
  mute: "M9 9v2a3 3 0 0 0 4.500 2.600M15 11V6a3 3 0 0 0-5.700-1.300M5 11a7 7 0 0 0 10.600 6M19 11a7 7 0 0 1-.600 2.800M12 18v3M4 4l16 16",
  sliders: "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4",
  dots: "M5 12h.01M12 12h.01M19 12h.01",
  plug: "M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8z",
  plane: "M21.500 2.500L11 13M21.500 2.500l-6.500 19-4-8.500-8.500-4z",
  power: "M12 3v9M18.400 6.600a9 9 0 1 1-12.800 0",
  mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3",
  send: "M12 20V5M5.5 11.5L12 5l6.5 6.5",
  down: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  cross: "M5 5l14 14M19 5L5 19",
  plus: "M12 5v14M5 12h14",
  bookmark: "M6 3h12v18l-6-4-6 4z",
  day: "M5 6h14a1 1 0 0 1 1 1v12a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1zM4 10.500h16M8.500 3.500V8M15.500 3.500V8",
  folder: "M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z",
  moon: "M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5A8.5 8.5 0 1 0 20.5 14.2Z",
  sun: "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8M12 2v2M12 20v2M4.9 4.900l1.4 1.400M17.7 17.700l1.4 1.400M2 12h2M20 12h2M4.9 19.100l1.4-1.400M17.7 6.300l1.4-1.4",
};
const petals = (share) => Math.floor(share * 6 + 1e-9);
function flower(size, share = 1, from = 6, age = Infinity) {
  // Petals after `from` open one by one. `age` is how long ago that began, so a redraw carries on instead of starting over.
  const lit = petals(share), moving = age < 2000;
  const petal = (k, on, extra) => h("path", { d: PETAL, fill: k % 2 ? "#F47A1F" : "#FFA24F", "fill-opacity": on ? 1 : 0.1, stroke: "#F47A1F", "stroke-width": 4, "stroke-linejoin": "round", ...extra });
  return h("svg", { width: size, height: size, viewBox: "0 0 200 200", "aria-hidden": "true" }, [...Array(6)].map((_, k) => {
    const fresh = moving && k >= from && k < lit;
    const top = petal(k, k < lit, fresh && { class: "new" });
    if (fresh) top.style.animationDelay = `${Math.round((k - from) * 110 - age)}ms`;
    return h("g", { transform: `rotate(${k * 60} 100 100)` }, fresh && petal(k, false), top);
  }));
}
const grown = new Map(); // task id -> petals now, petals before, and when they grew
function growth(task) {
  const now = petals(task.met / task.checks.length), was = grown.get(task.id);
  if (!was || was.now !== now) grown.set(task.id, { now, from: was ? was.now : now, at: was && now > was.now ? performance.now() : -Infinity });
  const { from, at } = grown.get(task.id);
  return { from, age: performance.now() - at };
}
function fullBloom(task) {
  const age = task && task.met === task.checks.length ? growth(task).age : Infinity;
  const svg = flower(120, 1, 0, age);
  if (age < 2000) { svg.setAttribute("class", "bloom"); svg.style.animationDelay = `${Math.round(-age)}ms`; }
  return h("div", { class: "flower" }, svg);
}
export const pill = (text, onclick, main = false, extra = {}) => h("button", { type: "button", class: main ? "pill main" : "pill", onclick, ...extra }, text);
const glass = (text, onclick, extra = {}) => pill(text, onclick, false, { class: "pill glass", ...extra });
const link = (text, onclick) => h("button", { type: "button", class: "link", onclick }, text);
const out = (text, href) => h("a", { class: "link", href, target: "_blank", rel: "noreferrer" }, text);
const cross = (label, onclick) => h("button", { type: "button", class: "icon", "aria-label": label, onclick }, icon(ICONS.cross, 14, { "stroke-width": 2.6 }));
/** A switch for something that's on or off. */
export const flip = (label, on, onchange) => h("input", { type: "checkbox", role: "switch", class: "switch", "aria-label": label, checked: on, onchange });
const time = (at) => new Date(at * 1000).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const mark = (met) =>
  h("svg", { width: 24, height: 24, viewBox: "0 0 24 24", role: "img", "aria-label": met ? t("Done") : t("Not done yet") },
    h("circle", { cx: 12, cy: 12, r: 10.8, fill: met ? "var(--done)" : "none", stroke: met ? "var(--done)" : "var(--line)", "stroke-width": 2 }),
    met && h("path", { d: "M7.4 12.4l3.2 3.2L16.8 9", fill: "none", stroke: "#fff", "stroke-width": 2.3, "stroke-linecap": "round", "stroke-linejoin": "round" }));

/* ---------- smooth changes ---------- */

// Messages are rebuilt when they change, so each new piece starts from where the old one was and glides on from there.
const still = matchMedia("(prefers-reduced-motion: reduce)");
let ready = false; // nothing moves on the first draw
const moves = () => ready && !still.matches && !document.hidden;
const glide = (el, frames, options) => moves() ? el.animate(frames, { duration: 420, easing: "cubic-bezier(.35, .15, .15, 1)", ...options }) : null;
const SHUT = { height: "0px", paddingTop: "0px", paddingBottom: "0px", marginBottom: "0px", opacity: 0, overflow: "clip" };
function shape(el) {
  const { height, paddingTop, paddingBottom, marginBottom, opacity } = getComputedStyle(el);
  return { height, paddingTop, paddingBottom, marginBottom, opacity, overflow: "clip" };
}
const boxOf = (node) => node.querySelector(".card") ?? node;
const tall = (el) => el.getBoundingClientRect().height;
const foldOf = (row) => row.querySelector(":scope > .fold");
const marksOf = (row) => [...row.querySelectorAll(".check > svg")];
const isOpen = (row) => !!row.querySelector('[aria-expanded="true"]');

export function replace(old, node) {
  const list = old.querySelector(".scroll"), at = list?.scrollTop, title = old.querySelector("h2")?.textContent;
  const knobs = new Map([...old.querySelectorAll(".switch")].map((s) => { const { backgroundPosition, backgroundColor } = getComputedStyle(s); return [s.getAttribute("aria-label"), { backgroundPosition, backgroundColor }]; }));
  const rows = new Map(), height = tall(boxOf(old)), opacity = getComputedStyle(old).opacity, top = old.getBoundingClientRect().top, boxTop = boxOf(old).getBoundingClientRect().top, down = boxOf(old).scrollTop;
  for (const row of old.querySelectorAll("[data-row]")) {
    const fold = foldOf(row);
    rows.set(row.dataset.row, { row, spot: row.getBoundingClientRect(), fold, shape: fold && shape(fold), open: isOpen(row), marks: marksOf(row).map((m) => m.getAttribute("aria-label")) });
  }
  old.replaceWith(node);
  if (list && node.querySelector("h2")?.textContent === title) node.querySelector(".scroll")?.scrollTo(0, at);
  if (down) boxOf(node).scrollTop = down;
  if (!moves()) return;
  if (opacity < 1) glide(node, { opacity: [opacity, 1] });
  for (const knob of node.querySelectorAll(".switch")) { // caught halfway, so it carries on from there
    const was = knobs.get(knob.getAttribute("aria-label")), { backgroundPosition, backgroundColor } = getComputedStyle(knob);
    if (was && was.backgroundPosition !== backgroundPosition) glide(knob, [was, { backgroundPosition, backgroundColor }], { duration: 200 });
  }
  let folding = false;
  for (const row of node.querySelectorAll("[data-row]")) {
    const was = rows.get(row.dataset.row), fold = foldOf(row);
    if (!was) { glide(row, { opacity: [0, 1] }, { delay: 160, fill: "backwards" }); continue; }
    was.kept = true;
    if (was.open !== isOpen(row)) {
      const turn = row.querySelector(".turn"), angles = ["rotate(0deg)", "rotate(180deg)"];
      if (turn) glide(turn, { transform: was.open ? angles.reverse() : angles });
    }
    if (fold) {
      const from = was.shape ?? SHUT, to = shape(fold);
      if (Math.abs(parseFloat(from.height) - parseFloat(to.height)) > 1 || from.opacity < 1) { glide(fold, [from, to]); folding = true; }
    } else if (was.fold) {
      was.fold.getAnimations().forEach((a) => a.cancel());
      was.fold.inert = true;
      row.append(was.fold);
      glide(was.fold, [was.shape, SHUT]).onfinish = () => was.fold.remove();
      folding = true;
    }
    const marks = marksOf(row);
    if (marks.length === was.marks.length) marks.forEach((m, i) => {
      if (m.getAttribute("aria-label") === was.marks[i]) return;
      glide(m, { opacity: [0, 1], transform: ["scale(.4)", "none"] });
      const button = m.parentNode.querySelector(".glass");
      if (button) glide(button, { opacity: [0, 1] });
    });
  }
  const from = node.getBoundingClientRect().top;
  const shifts = [...node.querySelectorAll("[data-row]")].map((row) => [row, rows.get(row.dataset.row), row.getBoundingClientRect().top - from]);
  for (const [row, was, at] of shifts) if (was && Math.abs(was.spot.top - top - at) > 1) glide(row, { transform: [`translateY(${was.spot.top - top - at}px)`, "none"] });
  const box = boxOf(node), now = tall(box);
  for (const { kept, row, spot } of rows.values()) if (!kept) { // fades inside its card, so it's clipped and carried along with it
    row.removeAttribute("data-row");
    row.classList.add("leaving");
    row.inert = true;
    row.style.top = `${spot.top - boxTop + box.scrollTop}px`;
    box.append(row);
    glide(row, { opacity: [getComputedStyle(row).opacity, 0] }, { duration: 180, easing: "ease-out", fill: "forwards" }).onfinish = () => row.remove();
  }
  if (folding || Math.abs(height - now) <= 1) return;
  glide(box, { height: [`${height}px`, `${now}px`], overflow: ["clip", "clip"] });
  if ([".field", ".undo", ".row", ".task"].some((s) => !old.querySelector(s) !== !node.querySelector(s))) for (const part of box.children) if (!part.matches("[data-row], .leaving, .sheet > h2")) glide(part, { opacity: [0, 1] });
}

const ghosts = h("div", { id: "ghosts", "aria-hidden": "true", inert: true });
function vanish(node, was) {
  node.remove();
  if (!was || !moves()) return;
  if (!ghosts.isConnected) thread.append(ghosts);
  ghosts.append(node);
  Object.assign(node.style, { width: `${was.width}px`, left: `${was.left - thread.getBoundingClientRect().left}px` });
  glide(node, { opacity: [getComputedStyle(node).opacity, 0] }, { duration: 180, easing: "ease-out", fill: "forwards" }).onfinish = () => node.remove();
  return () => { node.style.top = `${was.top - thread.getBoundingClientRect().top + thread.scrollTop}px`; };
}

const slides = new Set();
function slide(node, by) {
  const move = glide(node, { transform: [`translateY(${by}px)`, "none"] }, { duration: 420 + Math.min(260, Math.abs(by) / 4) });
  if (!move) return;
  slides.add(move);
  move.onfinish = () => slides.delete(move);
}
function settle(rows, before) {
  // Everything on screen starts where it was a moment ago. New messages come in with their neighbours.
  if (!moves()) return;
  const area = thread.getBoundingClientRect(), most = area.height * 3;
  const placed = rows.map(([key]) => {
    const { node } = drawn.get(key), now = node.getBoundingClientRect(), was = before.get(key);
    return { node, now, by: was && Math.max(-most, Math.min(most, was.top - now.top)) };
  });
  let near = placed.find((p) => p.by !== undefined)?.by ?? 0, fresh = 0;
  for (const { node, now, by } of placed) {
    const seen = (top) => top < area.bottom && top + now.height > area.top;
    if (by === undefined) {
      slide(node, near + 12);
      glide(node, { opacity: [0, 1] }, { delay: 70 * fresh++, fill: "backwards" });
    } else {
      near = by;
      if (Math.abs(by) > 1 && (seen(now.top) || seen(now.top + by))) slide(node, by);
    }
  }
}

let keys = false, composing = false; // whether they're using the keyboard, and whether a word is still being put together on it
addEventListener("keydown", () => { keys = true; }, true);
addEventListener("pointerdown", () => { keys = false; }, true);
addEventListener("compositionstart", () => { composing = true; });
addEventListener("compositionend", () => { composing = false; setTimeout(render); });
const midWord = (node) => composing && !!node?.contains(document.activeElement); // a redraw now would lose the word
const rowIn = (root, name) => name ? root.querySelector(`[data-row="${CSS.escape(name)}"]`) : null;
const CONTROL = "button, a[href], input, select, textarea", touch = matchMedia("(pointer: coarse)");
const controls = (root) => [root, ...root.querySelectorAll(CONTROL)].filter((c) => c.matches(CONTROL));
const nameOf = (control) => control.getAttribute("aria-label") ?? control.textContent;
/** Whoever is in something that's about to be redrawn keeps their place. With the keyboard, if what they pressed is gone, they go on with what took its place, or with what comes next. */
function keepFocus(old) {
  const at = document.activeElement;
  if (!old?.contains(at)) return () => {};
  const names = [...old.querySelectorAll("[data-row]")].map((r) => r.dataset.row), name = at.closest("[data-row]")?.dataset.row;
  const was = controls(rowIn(old, name) ?? old), spot = was.indexOf(at), select = at.matches("textarea, input[type=text]") && [at.selectionStart, at.selectionEnd];
  return (node) => {
    const row = name ? rowIn(node, name) : node, now = row ? controls(row) : [];
    const alike = now.filter((c) => c.tagName === at.tagName && nameOf(c) === nameOf(at)).sort((a, b) => Math.abs(now.indexOf(a) - spot) - Math.abs(now.indexOf(b) - spot))[0];
    const same = now.length === was.length && now[spot]?.tagName === at.tagName ? now[spot] : alike;
    if (same && !same.disabled) {
      same.focus({ preventScroll: true });
      if (select) same.setSelectionRange(...select);
      return;
    }
    if (!keys) return;
    const all = [...node.querySelectorAll("[data-row]")], after = names.slice(names.indexOf(name) + 1);
    const next = row ?? all.find((r) => !names.includes(r.dataset.row)) ?? all.find((r) => after.includes(r.dataset.row)) ?? all.at(-1) ?? node;
    const first = controls(next).find((c) => !c.disabled), title = node.querySelector("h2");
    (!first || (touch.matches && first.matches("input, textarea")) ? title : first)?.focus(); // on a phone a text field would bring up the keyboard
  };
}

let following = 0;
function follow(step) {
  // Keeps something in view while it grows, until it's done or the person scrolls.
  const mine = ++following, end = performance.now() + (moves() ? 460 : 0);
  const tick = () => { if (mine !== following) return; step(); if (performance.now() < end) requestAnimationFrame(tick); };
  tick();
}
for (const event of ["wheel", "touchmove", "keydown", "pointerdown"]) thread.addEventListener(event, () => { following++; }, { passive: true });

function relabel(el, text) {
  if (el.textContent === text) return;
  const width = el.offsetWidth;
  el.textContent = text;
  if (width && el.matches("button")) glide(el, { width: [`${width}px`, `${el.offsetWidth}px`], overflow: ["clip", "clip"] });
  else glide(el, { opacity: [0, 1] });
}

/* ---------- talking to the laptop ---------- */

async function act(action, data = {}) {
  let response;
  try {
    response = await fetch("/api/do", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ action, ...data }) });
  } catch {
    offline = true;
    ui.failed++;
    render();
    return false;
  }
  const body = await response.json().catch(() => ({}));
  ui.notice = response.ok ? "" : body.error || t("That didn't work.");
  if (!response.ok) render(true);
  return response.ok;
}
const waiting = () => { try { return JSON.parse(localStorage.getItem("karma-waiting") || "[]"); } catch { return []; } };
const keepWaiting = (list) => { try { localStorage.setItem("karma-waiting", JSON.stringify(list)); } catch { /* private mode */ } };

const addTask = (text) => act("add", { text });
async function say(text) {
  look("chat"); // the answer comes there
  if (!offline && (await act("say", { text }))) return;
  if (offline) { keepWaiting([...waiting(), text]); render(true); }
}
async function listen() {
  for (;;) {
    try {
      const response = await fetch(`/api/state?since=${S ? S.version : 0}`);
      if (response.status === 401) {
        thread.replaceChildren(h("div", { class: "karma" }, h("p", {}, t("This device isn't paired yet. Start Karma on your laptop and open the link it prints."))));
        $("status").textContent = t("Not paired");
        $("composer").hidden = true;
        return;
      }
      if (!response.ok) throw new Error();
      const next = await response.json();
      if (next.lang !== lang) await translate(next.lang);
      S = next;
      const back = offline;
      offline = false;
      misses = ui.failed = 0;
      if (back || waiting().length) {
        const list = waiting();
        keepWaiting([]);
        for (const text of list) await act("say", { text });
      }
      render();
    } catch {
      offline = true;
      misses++;
      render();
      await new Promise((done) => setTimeout(done, 3000));
    }
  }
}

/** Load a language's words, then draw everything again in them. */
async function translate(code) {
  try { table = code === "en" ? {} : await (await fetch(`/lang/${code}.json`)).json(); } catch { table = {}; }
  lang = document.documentElement.lang = code;
  for (const [selector, label] of [["#message", "Message Karma"], ["#composer", "Message Karma"], ["#mic", "Dictate a message"], ["#talk", "Talk with Karma live"], ["#send", "Send"], ["#more", "More"], ["#side", "Where Karma looks"], ["#board", "Your tasks"], ["#setup", "Setting up Karma"], ["#live", "Live mode"], ["#views", "What to show"], ["#latest", "Go to the latest message"]]) document.querySelector(selector).setAttribute("aria-label", t(label));
  $("message").placeholder = t("Message Karma");
  $("places-hint").textContent = t("Shows the folders Karma may look in");
  for (const { node } of drawn.values()) node.remove(); // what was drawn is in the old language
  drawn.clear();
  for (const id of Object.keys(panes)) delete panes[id];
  stepDrawn = -1;
  if (panel.open) openPanel(ui.page);
}

/* ---------- cards ---------- */

/** Text you change where it stands. It grows with its words, and stays one paragraph. */
function words(label, value, limit, oninput, extra = {}) {
  const fit = () => { if (!CSS.supports("field-sizing", "content")) { box.style.height = "auto"; box.style.height = `${box.scrollHeight}px`; } };
  const box = h("textarea", { class: "words", rows: 1, "aria-label": label, value, maxlength: limit, spellcheck: "false", ...extra,
    oninput: () => { if (/\n/.test(box.value)) box.value = box.value.replace(/\s*\n\s*/g, " "); fit(); oninput(box.value); },
    onkeydown: (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); box.blur(); } } });
  requestAnimationFrame(fit);
  return box;
}
/** The checks of a task as rows to change, take out or add to. `list` holds the texts, and `redraw` draws what they're part of. */
function checkRows(id, list, change, redraw, blank = "") {
  const on = (i) => { redraw(); [...document.querySelectorAll(`[data-checks="${CSS.escape(id)}"]`)].find((c) => c.offsetParent)?.querySelectorAll(".words")[i]?.focus(); };
  return h("div", { class: "checks", "data-checks": id },
    list.map((check, i) => h("div", { class: "line" }, mark(false),
      words(t("Check {n}", { n: i + 1 }), check.text ?? check, 120, (now) => change(i, now), { placeholder: t("What would prove it?") }),
      list.length > 1 && cross(t("Remove check {n}", { n: i + 1 }), () => { list.splice(i, 1); on(Math.max(0, i - 1)); }))),
    h("button", { type: "button", class: "line add", onclick: () => { list.push(blank && { ...blank }); on(list.length - 1); } }, icon(ICONS.plus, 24, { "stroke-width": 1.8 }), t("Add a check")));
}
/** Where to look, as a choice. */
function whereField(options, value, change) {
  const pick = h("select", { "aria-label": t("Where to look"), disabled: options.length < 2, onchange: () => change(pick.value) }, options.map((o) => h("option", { value: o.path }, o.label)));
  pick.value = value;
  return h("label", { class: "where" }, icon(ICONS.folder, 24, { "stroke-width": 1.6 }), h("span", {}, t("Look in")), pick, options.length > 1 && icon(ICONS.down, 16));
}

/** A time as the day it's on here, the way a date field wants it. */
const dayOf = (at) => { const d = new Date(at * 1000); return at ? `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}` : ""; };
/** The day something is due, to set or clear. */
function dueField(value, change) {
  const field = h("input", { type: "date", "aria-label": t("Due"), value, oninput: () => { change(field.value); clear.hidden = !field.value; field.classList.toggle("blank", !field.value); }, onclick: () => { try { field.showPicker(); } catch { /* typing works too */ } } });
  const clear = cross(t("Remove the due date"), (e) => { e.preventDefault(); field.value = ""; change(""); clear.hidden = true; field.classList.add("blank"); });
  clear.hidden = !value;
  field.classList.toggle("blank", !value);
  return h("label", { class: "where" }, icon(ICONS.day, 24, { "stroke-width": 1.6 }), h("span", {}, t("Due")), field, clear);
}

const checkLine = (task, check) => h("div", { class: "check" }, mark(check.met),
  h("div", {}, h("b", {}, check.text), h("div", { class: "mut" }, check.proof)),
  glass(check.met ? t("That's wrong") : t("Mark done"), () => act("flip", { task: task.id, check: check.id })));
const looking = (task) => h("div", { class: "mut" }, t("Looking in: {where}", { where: task.where }));
/** Change a task where it stands. The other places it could look are asked for once it's open. */
async function startEdit(task, key) {
  const edits = ui.editing[key] = { name: task.name, checks: task.checks.map((c) => ({ id: c.id, text: c.text })), due: dayOf(task.due), places: [{ path: "", label: task.where }], target: "" };
  render();
  const row = () => document.querySelector(`[data-row="${CSS.escape(key)}"]`);
  if (keys) row()?.querySelector(".words")?.focus({ preventScroll: true });
  follow(() => row()?.scrollIntoView({ block: "nearest" }));
  try {
    const response = await fetch(`/api/places?task=${encodeURIComponent(task.id)}`);
    if (!response.ok) return;
    edits.places = await response.json();
    edits.target = edits.places[0].path;
    render();
  } catch { /* it keeps the place it has */ }
}
const editing = (starts) => Object.entries(ui.editing).filter(([k]) => k.startsWith(starts)).map(([k, v]) => [k, v.checks?.length, v.places?.length]);
function editor(task, key, edits) {
  const close = () => { delete ui.editing[key]; render(); };
  const moved = () => edits.target !== edits.places[0].path;
  const save = async () => {
    const { name, checks, due, target } = edits;
    if (await act("edit", { task: task.id, checks, ...(name.trim() && name !== task.name && { name }), ...(moved() && { target }), ...(due !== dayOf(task.due) && { due }) })) close();
  };
  const hint = h("div", { class: "mut", hidden: !moved() }, t("What's there already won't count, only what you do from now on."));
  return [
    h("div", { class: "naming" }, words(t("Task"), edits.name, 80, (now) => { edits.name = now; })),
    checkRows(key, edits.checks, (i, now) => { edits.checks[i].text = now; }, render, { text: "" }),
    whereField(edits.places, edits.target, (now) => { edits.target = now; hint.hidden = !moved(); }), hint,
    dueField(edits.due, (now) => { edits.due = now; }),
    h("div", { class: "row" }, pill(t("Save"), save, true), pill(t("Cancel"), close))];
}

function taskRow(task, key, startOpen) {
  const open = ui.open[key] ?? !!startOpen;
  const edits = ui.editing[key];
  const toggle = () => {
    ui.open[key] = !open;
    delete ui.editing[key];
    render();
    if (!open) follow(() => document.querySelector(`[data-row="${key}"]`)?.scrollIntoView({ block: "nearest" }));
  };
  const { from, age } = growth(task);
  const row = h("div", { class: "task", "data-row": key },
    h("button", { type: "button", class: "head", "aria-expanded": String(open), onclick: toggle },
      flower(54, task.met / task.checks.length, from, age),
      h("span", {}, h("b", {}, task.name), h("span", { class: task.late ? "mut late" : "mut" }, task.status)),
      icon(ICONS.down, 18, { class: "turn" })));
  if (!open) return row;
  const body = h("div", { class: "body fold" });
  if (edits) {
    body.append(...editor(task, key, edits));
  } else {
    body.append(...task.checks.map((check) => checkLine(task, check)));
    const next = task.checks.find((c) => !c.met);
    body.append(looking(task),
      h("div", { class: "row" },
        next && task.drafts && pill(t("Draft it for me"), () => act("draft", { task: task.id, check: next.id }), true, { disabled: S.busy }),
        next && shows(task, pill),
        pill(t("Edit"), () => startEdit(task, key), false, { "aria-label": t("Edit {name}", { name: task.name }) }),
        pill(t("Delete"), () => act("delete", { task: task.id }), false, { "aria-label": t("Delete {name}", { name: task.name }) })));
  }
  row.append(body);
  return row;
}
/** A way to get to the work itself: the file, or the page on GitHub. */
const shows = (task, make, main = false) => task.link ? h("a", { class: `${make === glass ? "pill glass" : "pill"}${main ? " main" : ""}`, href: task.link, target: "_blank", rel: "noreferrer" }, t("Open on GitHub"))
  : task.file && S.local && (make === glass ? glass(t("Open {name}", { name: task.file }), () => act("open", { task: task.id })) : pill(t("Open {name}", { name: task.file }), () => act("open", { task: task.id }), main));
const removedRow = () => h("div", { class: "task pad", "data-row": "removed" },
  h("div", { class: "undo" }, h("span", { class: "mut" }, t('Deleted "{name}"', { name: S.removed.name })), glass(t("Undo"), () => act("restore"))));
const isOpenTask = (task) => task.met < task.checks.length;
/** The tasks as they matter: the one to start with, then by when they're due. What's finished comes newest first. */
function inOrder() {
  const rank = (task) => [S.first?.task === task.id ? 0 : 1, task.due || Infinity];
  const open = S.tasks.filter(isOpenTask).map((task) => [rank(task), task]).sort(([a], [b]) => a[0] - b[0] || (a[1] === b[1] ? 0 : a[1] - b[1])).map(([, task]) => task);
  return { open, done: S.tasks.filter((task) => !isOpenTask(task)).reverse() };
}
const orders = {}; // which tasks each list last had, in order
const hadIn = (list, gone) => !!orders[list]?.includes(gone.id);
/** A row for each task. One that was just deleted leaves the way to take it back right where it was. */
function listed(list, tasks, row, gone) {
  const rows = tasks.map(row), ids = tasks.map((task) => task.id);
  if (gone && hadIn(list, gone)) {
    const next = orders[list].slice(orders[list].indexOf(gone.id) + 1).find((id) => ids.includes(id)), at = next ? ids.indexOf(next) : ids.length;
    rows.splice(at, 0, removedRow());
    ids.splice(at, 0, gone.id);
  }
  orders[list] = ids;
  return rows;
}
/** The list, when they ask for it in the thread. What's still to do comes first. */
function listCard(m) {
  const { open, done } = inOrder(), key = `${m.id}:all`, few = ui.open[key] ? done : done.slice(0, 3), row = (task) => taskRow(task, `${m.id}:${task.id}`);
  return h("div", { class: "card" }, listed(`${m.id}:open`, open, row, S.removed), listed(`${m.id}:done`, few, row, S.removed),
    few.length < done.length && h("div", { class: "task more" }, link(t("Show all {n}", { n: S.tasks.length }), () => { ui.open[key] = true; render(); })));
}
/** What Karma will look for, to correct and agree to. In the thread it's a card, on the board it's something that needs them. */
function draftCard(m, box = "card", title = true) {
  const local = (ui.lines[m.id] ??= { name: m.name, checks: [...m.checks], target: m.options[0].path, due: dayOf(m.due) });
  const ready = local.checks.some((c) => c.trim());
  const confirm = async () => {
    const { due, ...rest } = local;
    if (await act("confirm", { message: m.id, ...rest, ...(due !== dayOf(m.due) && { due }) }) && box === "need" && !keys) $("board").scrollTo({ top: 0, behavior: moves() ? "smooth" : "auto" });
  };
  const go = pill(t("Looks right"), confirm, true, { disabled: !ready });
  const hint = h("div", { class: "mut", hidden: ready }, t("Add at least one check, so I know what to look for."));
  const watch = () => { const ok = local.checks.some((c) => c.trim()); go.disabled = !ok; hint.hidden = ok; };
  return h("div", { class: `${box} plan` },
    box === "need" && title && [h("b", {}, t("Does this look right?")), m.text && h("div", { class: "mut" }, m.text)],
    h("div", { class: "head" }, flower(54, 0), h("div", {}, words(t("Task"), local.name, 80, (now) => { local.name = now; }), h("div", { class: "mut" }, t("Tap any of this to change it")))),
    checkRows(m.id, local.checks, (i, now) => { local.checks[i] = now; watch(); }, () => render(true)),
    hint,
    whereField(m.options, local.target, (now) => { local.target = now; }),
    dueField(local.due, (now) => { local.due = now; }),
    h("div", { class: "row" }, go, pill(t("Not a task"), () => act("drop", { message: m.id }))));
}
function suggestionCard(m, box = "card pad") {
  const item = S.suggestions[m.suggestion];
  if (!item) return null;
  const id = m.suggestion, editing = ui.editing["s" + id];
  const redraw = () => render(true);
  if (item.status === "settled") return h("div", { class: "card pad mut" }, t("You no longer need this one."));
  if (item.status !== "open") {
    return h("div", { class: "card pad" }, h("div", { class: "draftline" }, item.text),
      h("div", { class: "undo" }, h("span", { class: "mut" }, item.status === "added" ? t("Added to {name}", { name: item.name }) : t("You said it's already done")), glass(t("Undo"), () => act("undo", { suggestion: id }))));
  }
  const text = editing ?? item.text;
  return h("div", { class: box },
    box !== "card pad" && h("b", {}, m.text),
    editing === undefined ? h("div", { class: "draftline" }, text)
      : h("textarea", { class: "field", rows: 4, "aria-label": t("Text to add"), value: text, oninput: (e) => { ui.editing["s" + id] = e.target.value; } }),
    item.after && h("div", { class: "mut" }, t('Goes under "{heading}"', { heading: item.after.replace(/^#+\s*/, "") })),
    h("div", { class: "row" },
      pill(t("Add to {name}", { name: item.name.split("/").pop() }), async () => { if (await act("apply", { suggestion: id, text: ui.editing["s" + id] ?? item.text })) delete ui.editing["s" + id]; }, true),
      editing === undefined ? pill(t("Edit"), () => { ui.editing["s" + id] = item.text; redraw(); }) : pill(t("Cancel"), () => { delete ui.editing["s" + id]; redraw(); }),
      pill(t("Already done"), () => act("told", { suggestion: id }))));
}
const forgetting = (x) => cross(t('Forget "{name}"', { name: x.text }), () => act("forget", { memory: x.id }));
/** Says that Karma noted something, with the way to take it back. */
const memoryNote = (m) => S.memory.some((x) => x.id === m.memory)
  ? h("div", { class: "card memo" }, h("span", { class: "grow" }, t("I'll remember: {x}", { x: m.note })), forgetting({ id: m.memory, text: m.note }))
  : h("div", { class: "mut" }, t("Forgotten."));
const memoryList = () => h("div", { class: "card pad" }, S.memory.length
  ? S.memory.map((x) => h("div", { class: "line edit" }, h("span", { class: "grow" }, x.text), forgetting(x)))
  : h("div", { class: "mut" }, t("Nothing yet. Tell me about yourself and I'll keep what's useful.")));
function sentCard() {
  if (!S.sent.length) return h("div", { class: "card pad mut" }, t("Nothing has been sent yet."));
  return h("div", { class: "card" }, h("div", { class: "pad" }, S.sent.map((x) => {
    const open = ui.sent[x.id];
    return h("div", { class: "line", "data-row": `sent${x.id}` },
      h("button", { type: "button", class: "sent", "aria-expanded": String(!!open), onclick: () => { ui.sent[x.id] = !open; render(); } },
        h("span", {}, h("b", {}, x.what), h("span", { class: "mut" }, `${x.why}, ${x.model}`)), h("time", { class: "mut" }, time(x.at))),
      open && h("pre", { class: "fold" }, x.body || t("The recording isn't kept.")));
  })));
}
const folderRow = (f) => h("label", { class: "pick line" }, h("span", {}, f.label, f.full && h("span", { class: "mut" }, t("Too many files to follow the deepest ones"))),
  flip(t("Look in {name}", { name: f.label }), f.on, () => act("toggle_folder", { path: f.path })));
const pickFolders = (id) => { ui.adding = id; ui.picked = ui.browse = null; render(); };
/** The folders Karma may look in, or its plugins. Shown in the thread when asked for, and in the settings. */
function placesCard(m) {
  if (m.app !== undefined) {
    const app = S.local && connecting(m);
    return app ? connectCard(m, app) : appList(m);
  }
  if (ui.adding === m.id) return folderCard();
  return h("div", { class: "card pad" }, S.folders.map(folderRow), S.local && h("div", { class: "row" }, pill(t("Add a folder"), () => pickFolders(m.id))));
}
const placesFrom = (m) => m.app !== undefined ? [S.apps, connecting(m)?.id, ui.signing] : [S.folders, ui.adding === m.id && [ui.browse?.path, [...(ui.picked?.keys() ?? [])]]];
async function quit() { if ((await act("quit")) || offline) window.close(); }

const dueRow = (d) => h("div", { class: "line app", "data-row": `due${d.item}` },
  h("span", {}, h("b", {}, d.name), h("span", { class: "mut" }, [d.where, d.when && t(d.late ? "was due {when}" : "due {when}", { when: d.when })].filter(Boolean).join(", "))),
  d.added ? h("span", { class: "mut" }, t("On your list")) : glass(t("Add"), () => act("track", { item: d.item })));
function dueCard() {
  if (!S.due.length) return h("div", { class: "card pad mut" }, t("Nothing is waiting any more."));
  return h("div", { class: "card pad" }, S.due.map(dueRow));
}

/** A loose end from the user's own notes or email. */
const looseRow = (n) => h("div", { class: "line app", "data-row": `loose${n.id}` },
  h("span", {}, h("b", {}, n.text), h("span", { class: "mut" }, [n.where, n.when && t(n.late ? "was due {when}" : "due {when}", { when: n.when })].filter(Boolean).join(", "))),
  glass(t("Add"), () => act("take", { noticed: n.id }), { "aria-label": t("Add {name}", { name: n.text }), disabled: S.busy }), cross(t('Don\'t show "{name}" again', { name: n.text }), () => act("hush", { noticed: n.id })));
const looseCard = () => h("div", { class: "card pad" }, S.noticed.length ? S.noticed.map(looseRow) : h("div", { class: "mut" }, t("Nothing is left open here.")));

const DID = { tick: 'Ticked "{x}"', finished: 'Finished "{x}"', ask: 'Asked about "{x}"', draft: 'Wrote a draft for "{x}"', added: "Added a draft to {x}", watch: 'Started watching for "{x}"' };
const did = (e) => DID[e.kind] ? t(DID[e.kind], { x: e.text }) : e.text;
function dayName(at) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at * 1000).setHours(0, 0, 0, 0)) / 86400000);
  return days === 0 ? t("Today") : days === 1 ? t("Yesterday") : new Date(at * 1000).toLocaleDateString(locale(), { weekday: "long", day: "numeric", month: "long" });
}
function logCard() {
  const days = Map.groupBy ? Map.groupBy([...S.log].reverse(), (e) => dayName(e.at)) : new Map([[t("Lately"), [...S.log].reverse()]]);
  return h("div", { class: "card pad" }, h("div", { class: "scroll" }, [...days].map(([name, all]) => h("div", { class: "days" }, h("b", {}, name),
    all.map((e) => h("div", { class: "did" }, h("span", {}, did(e)), h("time", { class: "mut" }, time(e.at))))))));
}
/** The one thing to start with, why, and a way straight into it. */
function firstRow(task) {
  const { check, draft } = S.first, opens = shows(task, pill, true);
  return h("div", { class: "row" }, opens,
    draft && pill(t("Draft what's missing"), () => act("draft", { task: task.id, check }), !opens, { disabled: S.busy }),
    pill(t("Not today"), () => act("later", { task: task.id })));
}
const looseShown = () => S.messages.some((m) => m.kind === "noticed");
function briefCard() {
  const task = S.first && S.tasks.find((t) => t.id === S.first.task), wide = roomy.matches, waits = S.due.filter((d) => !d.added);
  return h("div", { class: "stack" },
    task && h("div", { class: "card alert" }, flower(44, task.met / task.checks.length), h("div", {}, h("h2", {}, t('Start with "{name}"', { name: task.name })), h("div", { class: "mut" }, S.first.why), firstRow(task))),
    !wide && waits.length > 0 && h("div", { class: "card pad" }, waits.slice(0, 3).map(dueRow)),
    !wide && S.noticed.length > 0 && !looseShown() && looseCard());
}

/* ---------- plugins ---------- */

// The paths are from Simple Icons (CC0). The names and marks belong to their owners.
const LOGOS = {
  calendar: "M18.316 5.684H24v12.632h-5.684V5.684zM5.684 24h12.632v-5.684H5.684V24zM18.316 5.684V0H1.895A1.894 1.894 0 0 0 0 1.895v16.421h5.684V5.684h12.632zm-7.207 6.25v-.065c.272-.144.5-.349.687-.617s.279-.595.279-.982c0-.379-.099-.72-.3-1.025a2.05 2.05 0 0 0-.832-.714 2.703 2.703 0 0 0-1.197-.257c-.6 0-1.094.156-1.481.467-.386.311-.65.671-.793 1.078l1.085.452c.086-.249.224-.461.413-.633.189-.172.445-.257.767-.257.33 0 .602.088.816.264a.86.86 0 0 1 .322.703c0 .33-.12.589-.36.778-.24.19-.535.284-.886.284h-.567v1.085h.633c.407 0 .748.109 1.02.327.272.218.407.499.407.843 0 .336-.129.614-.387.832s-.565.327-.924.327c-.351 0-.651-.103-.897-.311-.248-.208-.422-.502-.521-.881l-1.096.452c.178.616.505 1.082.977 1.401.472.319.984.478 1.538.477a2.84 2.84 0 0 0 1.293-.291c.382-.193.684-.458.902-.794.218-.336.327-.72.327-1.149 0-.429-.115-.797-.344-1.105a2.067 2.067 0 0 0-.881-.689zm2.093-1.931l.602.913L15 10.045v5.744h1.187V8.446h-.827l-2.158 1.557zM22.105 0h-3.289v5.184H24V1.895A1.894 1.894 0 0 0 22.105 0zm-3.289 23.5l4.684-4.684h-4.684V23.5zM0 22.105C0 23.152.848 24 1.895 24h3.289v-5.184H0v3.289z",
  codeforces: "M4.5 7.5C5.328 7.5 6 8.172 6 9v10.5c0 .828-.672 1.5-1.5 1.5h-3C.673 21 0 20.328 0 19.5V9c0-.828.673-1.5 1.5-1.5h3zm9-4.5c.828 0 1.5.672 1.5 1.5v15c0 .828-.672 1.5-1.5 1.5h-3c-.827 0-1.5-.672-1.5-1.5v-15c0-.828.673-1.5 1.5-1.5h3zm9 7.5c.828 0 1.5.672 1.5 1.5v7.5c0 .828-.672 1.5-1.5 1.5h-3c-.828 0-1.5-.672-1.5-1.5V12c0-.828.672-1.5 1.5-1.5h3z",
  leetcode: "M13.483 0a1.374 1.374 0 0 0-.961.438L7.116 6.226l-3.854 4.126a5.266 5.266 0 0 0-1.209 2.104 5.35 5.35 0 0 0-.125.513 5.527 5.527 0 0 0 .062 2.362 5.83 5.83 0 0 0 .349 1.017 5.938 5.938 0 0 0 1.271 1.818l4.277 4.193.039.038c2.248 2.165 5.852 2.133 8.063-.074l2.396-2.392c.54-.54.54-1.414.003-1.955a1.378 1.378 0 0 0-1.951-.003l-2.396 2.392a3.021 3.021 0 0 1-4.205.038l-.02-.019-4.276-4.193c-.652-.64-.972-1.469-.948-2.263a2.68 2.68 0 0 1 .066-.523 2.545 2.545 0 0 1 .619-1.164L9.13 8.114c1.058-1.134 3.204-1.27 4.43-.278l3.501 2.831c.593.48 1.461.387 1.94-.207a1.384 1.384 0 0 0-.207-1.943l-3.5-2.831c-.8-.647-1.766-1.045-2.774-1.202l2.015-2.158A1.384 1.384 0 0 0 13.483 0zm-2.866 12.815a1.38 1.38 0 0 0-1.38 1.382 1.38 1.38 0 0 0 1.38 1.382H20.79a1.38 1.38 0 0 0 1.38-1.382 1.38 1.38 0 0 0-1.38-1.382z",
  canvas: "m11.996 0-5.11 2.878L12 5.76l5.115-2.878ZM6.032 3.36.918 6.237 6.036 9.12l5.115-2.879Zm11.929 0-5.112 2.878 5.115 2.882 5.118-2.879zM12 11.52.918 17.76 12 24l11.082-6.241Z",
  classroom: "M1.6367 1.6367C.7322 1.6367 0 2.369 0 3.2734v17.4532c0 .9045.7322 1.6367 1.6367 1.6367h20.7266c.9045 0 1.6367-.7322 1.6367-1.6367V3.2734c0-.9045-.7322-1.6367-1.6367-1.6367H1.6367zm.545 2.1817h19.6367v16.3632h-2.7266v-1.0898h-4.9102v1.0898h-12V3.8184zM12 8.1816c-.9046 0-1.6367.7322-1.6367 1.6368 0 .9045.7321 1.6367 1.6367 1.6367.9046 0 1.6367-.7322 1.6367-1.6367 0-.9046-.7321-1.6368-1.6367-1.6368zm-4.3633 1.9102c-.6773 0-1.2285.5493-1.2285 1.2266 0 .6772.5512 1.2265 1.2285 1.2265.6773 0 1.2266-.5493 1.2266-1.2265 0-.6773-.5493-1.2266-1.2266-1.2266zm8.7266 0c-.6773 0-1.2266.5493-1.2266 1.2266 0 .6772.5493 1.2265 1.2266 1.2265.6773 0 1.2285-.5493 1.2285-1.2265 0-.6773-.5512-1.2266-1.2285-1.2266zM12 12.5449c-1.179 0-2.4128.4012-3.1484 1.0059-.384-.1198-.8043-.1875-1.2149-.1875-1.3136 0-2.7285.695-2.7285 1.5586v.8965h14.1836v-.8965c0-.8637-1.4149-1.5586-2.7285-1.5586-.4106 0-.831.0677-1.2149.1875-.7356-.6047-1.9694-1.0059-3.1484-1.0059Z",
  drive: "M12.01 1.485c-2.082 0-3.754.02-3.743.047.01.02 1.708 3.001 3.774 6.62l3.76 6.574h3.76c2.081 0 3.753-.02 3.742-.047-.005-.02-1.708-3.001-3.775-6.62l-3.76-6.574zm-4.76 1.73a789.828 789.861 0 0 0-3.63 6.319L0 15.868l1.89 3.298 1.885 3.297 3.62-6.335 3.618-6.33-1.88-3.287C8.1 4.704 7.255 3.22 7.25 3.214zm2.259 12.653-.203.348c-.114.198-.96 1.672-1.88 3.287a423.93 423.948 0 0 1-1.698 2.97c-.01.026 3.24.042 7.222.042h7.244l1.796-3.157c.992-1.734 1.85-3.23 1.906-3.323l.104-.167h-7.249z",
  notion: "M4.459 4.208c.746.606 1.026.56 2.428.466l13.215-.793c.28 0 .047-.28-.046-.326L17.86 1.968c-.42-.326-.981-.7-2.055-.607L3.01 2.295c-.466.046-.56.28-.374.466zm.793 3.08v13.904c0 .747.373 1.027 1.214.98l14.523-.84c.841-.046.935-.56.935-1.167V6.354c0-.606-.233-.933-.748-.887l-15.177.887c-.56.047-.747.327-.747.933zm14.337.745c.093.42 0 .84-.42.888l-.7.14v10.264c-.608.327-1.168.514-1.635.514-.748 0-.935-.234-1.495-.933l-4.577-7.186v6.952L12.21 19s0 .84-1.168.84l-3.222.186c-.093-.186 0-.653.327-.746l.84-.233V9.854L7.822 9.76c-.094-.42.14-1.026.793-1.073l3.456-.233 4.764 7.279v-6.44l-1.215-.139c-.093-.514.28-.887.747-.933zM1.936 1.035l13.31-.98c1.634-.14 2.055-.047 3.082.7l4.249 2.986c.7.513.934.653.934 1.213v16.378c0 1.026-.373 1.634-1.68 1.726l-15.458.934c-.98.047-1.448-.093-1.962-.747l-3.129-4.06c-.56-.747-.793-1.306-.793-1.96V2.667c0-.839.374-1.54 1.447-1.632z",
  todoist: "M21 0H3C1.35 0 0 1.35 0 3v3.858s3.854 2.24 4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.608 8.136-4.675.279-.161.58-.107.748-.01.164.097.606.348.84.48.232.134.221.502.013.622l-9.712 5.59c-.346.2-.69.204-1.048.002C3.478 10.907.998 9.463 0 8.882v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.008.164.096.606.347.84.48.232.133.221.5.013.62-.208.121-9.288 5.346-9.712 5.59-.346.2-.69.205-1.048.002C3.478 14.951.998 13.506 0 12.926v2.02l4.098 2.38c.31.18.694.177 1.004 0 .26-.147 8.02-4.609 8.136-4.676.279-.16.58-.106.748-.009.164.097.606.348.84.48.232.133.221.502.013.622l-9.712 5.59c-.346.199-.69.204-1.048.001C3.478 18.994.998 17.55 0 16.97V21c0 1.65 1.35 3 3 3h18c1.65 0 3-1.35 3-3V3c0-1.65-1.35-3-3-3z",
  gitlab: "m23.6004 9.5927-.0337-.0862L20.3.9814a.851.851 0 0 0-.3362-.405.8748.8748 0 0 0-.9997.0539.8748.8748 0 0 0-.29.4399l-2.2055 6.748H7.5375l-2.2057-6.748a.8573.8573 0 0 0-.29-.4412.8748.8748 0 0 0-.9997-.0537.8585.8585 0 0 0-.3362.4049L.4332 9.5015l-.0325.0862a6.0657 6.0657 0 0 0 2.0119 7.0105l.0113.0087.03.0213 4.976 3.7264 2.462 1.8633 1.4995 1.1321a1.0085 1.0085 0 0 0 1.2197 0l1.4995-1.1321 2.4619-1.8633 5.006-3.7489.0125-.01a6.0682 6.0682 0 0 0 2.0094-7.003z",
  kaggle: "M.1025 7.3475c-.0681 0-.1022.0341-.1022.102v6.752c0 .0681.034.1022.1022.1022h.7049c.068 0 .1022-.034.1022-.1023v-1.481l.4187-.3985 1.5016 1.91c.041.0477.0884.0716.143.0716h.9091c.0476 0 .0748-.0135.0817-.0407.0135-.041.0066-.075-.0206-.1023l-1.9816-2.4618 1.9002-1.8384c.0204-.0205.0237-.051.01-.092-.0137-.0339-.0408-.051-.0816-.051h-.9398c-.0477 0-.0953.024-.143.0716L.9096 11.607V7.4496c0-.0679-.0342-.102-.1022-.102zm18.0417 0c-.068 0-.102.0341-.102.102v6.752c0 .0681.034.102.102.102h.705c.068 0 .102-.034.102-.102v-6.752c0-.068-.034-.102-.102-.102zM5.961 9.6254c-.5653 0-1.11.1806-1.6343.5415-.0545.0545-.0648.102-.0307.143l.3676.5208c.0272.0477.0717.0545.133.0204.3948-.2722.783-.4086 1.1644-.4086.2927 0 .5158.0886.669.2656.1532.1771.2197.3917.1992.6436-.6606.0681-1.1545.1495-1.4813.245-.8308.2383-1.2461.6913-1.2461 1.3586 0 .4222.1533.7695.4598 1.0419.3132.2654.6845.3982 1.1134.3982.4698 0 .8545-.1125 1.1542-.3372v.1432c0 .0682.0374.102.1123.102h.7048c.068 0 .102-.0338.102-.102V11.372c0-.6604-.2245-1.1406-.6739-1.4403-.3065-.2043-.6776-.3063-1.1134-.3063zm4.3225 0c-.6742 0-1.195.2622-1.5627.7865-.3133.4359-.4699.9671-.4699 1.5936 0 .6604.1634 1.2087.4903 1.6444.3744.4972.892.7455 1.5526.7455.5313 0 .9567-.1327 1.2768-.3982v.531c0 .858-.4122 1.287-1.236 1.287-.361 0-.732-.1907-1.1132-.572a.098.098 0 00-.0716-.0306c-.034 0-.0613.0102-.0817.0307l-.4802.48c-.0408.0613-.0375.1124.0103.1532.1361.1157.2554.2129.3576.2911.102.0783.1905.1413.2656.189.354.1975.7284.2961 1.1235.2961.6808 0 1.207-.1925 1.5781-.577.3711-.3848.5567-.9484.5567-1.6903V9.8196c0-.068-.034-.102-.102-.102h-.705c-.0682 0-.1021.034-.1021.102v.2043c-.3471-.2657-.7763-.3985-1.287-.3985zm4.8021 0c-.6742 0-1.195.2622-1.5627.7865-.3132.4359-.4699.9671-.4699 1.5936 0 .6604.1633 1.2087.4903 1.6444.3744.4972.892.7455 1.5526.7455.5311 0 .9566-.1327 1.2768-.3982v.531c0 .858-.4122 1.287-1.236 1.287-.361 0-.732-.1907-1.1133-.572a.098.098 0 00-.0716-.0306c-.034 0-.0612.0102-.0816.0307l-.48.48c-.0409.0613-.0376.1124.01.1532.1363.1157.2555.2129.3576.2911.1021.0783.1906.1413.2657.189.354.1975.7285.2961 1.1237.2961.6808 0 1.2068-.1925 1.5781-.577.371-.3848.5565-.9484.5565-1.6903V9.8196c0-.068-.034-.102-.102-.102h-.7049c-.0682 0-.1022.034-.1022.102v.2043c-.3474-.2657-.7763-.3985-1.287-.3985zm6.7457 0c-.6537 0-1.185.211-1.5936.6332-.4427.4632-.664 1.0283-.664 1.6956 0 .7083.225 1.2905.6743 1.7467.463.463 1.042.6945 1.7366.6945.6467 0 1.2154-.1838 1.7057-.5515.0545-.041.0545-.0884 0-.143l-.4802-.4903c-.041-.0409-.0919-.0409-.1533 0-.2998.2112-.6368.3167-1.0112.3167-.4222 0-.7729-.119-1.052-.3576-.2452-.2248-.3882-.5038-.429-.8375h3.3197c.0679 0 .1022-.0341.1022-.1023l.01-.2244c.0341-.6878-.1668-1.26-.6025-1.7162-.4224-.4426-.9432-.664-1.5627-.664zm-.0206.7865c.3268 0 .6062.1056.8377.3166.2452.211.371.4734.378.7865h-2.4618c.0613-.3269.2077-.5925.4392-.7968.2313-.2042.5004-.3063.8069-.3063zm-11.4249.102c.6196 0 1.0146.2181 1.1848.6538v1.6854c-.1702.4358-.5755.6538-1.2155.6538-.3133 0-.5687-.0986-.7661-.2963-.2656-.2518-.3983-.6538-.3983-1.2053 0-.9941.3984-1.4914 1.1951-1.4914zm4.802 0c.6196 0 1.0148.2181 1.1851.6538h-.0002v1.6854c-.1703.4358-.5755.6538-1.2155.6538-.3132 0-.5686-.0986-.7661-.2963-.2655-.2518-.3983-.6538-.3983-1.2053 0-.9941.3983-1.4914 1.195-1.4914zm-8.3586 1.6547v1.0215c-.286.286-.6675.412-1.1441.3779-.1703-.0135-.32-.0663-.4493-.1582-.1294-.0919-.2045-.2129-.2249-.3627-.0341-.2657.1158-.47.4495-.6129.2452-.1088.7013-.1974 1.3688-.2656z",
  gmail: "M24 5.457v13.909c0 .904-.732 1.636-1.636 1.636h-3.819V11.73L12 16.64l-6.545-4.910v9.273H1.636A1.636 1.636 0 0 1 0 19.366V5.457c0-2.023 2.309-3.178 3.927-1.964L5.455 4.640 12 9.548l6.545-4.910 1.528-1.145C21.690 2.280 24 3.434 24 5.457z",
  github: "M12 .297c-6.630 0-12 5.373-12 12 0 5.303 3.438 9.800 8.205 11.385.6.113.82-.258.82-.577 0-.285-.010-1.040-.015-2.040-3.338.724-4.042-1.610-4.042-1.610C4.422 18.070 3.633 17.700 3.633 17.700c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.070 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.760-1.605-2.665-.300-5.466-1.332-5.466-5.930 0-1.310.465-2.380 1.235-3.220-.135-.303-.540-1.523.105-3.176 0 0 1.005-.322 3.300 1.230.960-.267 1.980-.399 3-.405 1.020.006 2.040.138 3 .405 2.280-1.552 3.285-1.230 3.285-1.230.645 1.653.240 2.873.120 3.176.765.840 1.230 1.910 1.230 3.220 0 4.610-2.805 5.625-5.475 5.920.420.360.810 1.096.810 2.220 0 1.606-.015 2.896-.015 3.286 0 .315.210.690.825.570C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12",
  moodle: "M12 4L0 9.200l12 5.200 9-3.900v6.200h2V9.200zM5 13.200v4.300c0 1.500 3.100 2.900 7 2.900s7-1.400 7-2.900v-4.300l-7 3.100z",
};
// Brand colours. GitHub and Notion are black, so they take the text's colour and show up in either theme.
const COLOURS = { gmail: "#ea4335", moodle: "#f98012", calendar: "#4285f4", codeforces: "#1f8acb", leetcode: "#ffa116", canvas: "#2a7ba0", classroom: "#0f9d58",
  drive: "#4285f4", todoist: "#e44332", gitlab: "#fc6d26", kaggle: "#20beff" };
const logo = (app) => h("div", { class: "logo" }, h("svg", { width: 20, height: 20, viewBox: "0 0 24 24", fill: COLOURS[app.id] ?? "currentColor", "aria-hidden": "true" }, h("path", { d: LOGOS[app.id] })));

const SEES = { gmail: "Email you send", github: "Pull requests, issues, reviews and pushes", moodle: "Assignments and quizzes" };
const TOKEN = "https://github.com/settings/personal-access-tokens/new?name=Karma&description=Lets+Karma+see+what+you+finished.+Read-only.&contents=read&issues=read&pull_requests=read&statuses=read&actions=read&expires_in=90";
const seen = (a) => SEES[a.id] ?? a.sees.replace(/ they | their /g, (w) => w === " they " ? " you " : " your ").replace(/^./, (c) => c.toUpperCase());
const connecting = (m) => { const app = S.apps.find((a) => a.id === (ui.connect[m.id] ?? m.app)); return app && (!app.connected || app.refused) ? app : null; };
const openApp = (m, id) => { ui.connect[m.id] = id; ui.given = {}; ui.notice = ""; render(); };
function appRow(m, a) {
  const again = a.refused && S.local && glass(t("Connect again"), () => openApp(m, a.id));
  if (!a.connected) return h("div", { class: "line app" }, logo(a), h("span", {}, h("b", {}, a.name), h("span", { class: "mut" }, t(seen(a)))), S.local && glass(t("Connect"), () => openApp(m, a.id), { "aria-label": t("Connect {name}", { name: a.name }) }));
  return h("div", { class: "line app" }, logo(a), h("span", {}, h("b", {}, a.name), h("span", { class: a.trouble ? "mut late" : "mut" }, a.trouble || a.who)),
    again || (S.local && glass(t("Disconnect"), () => act("disconnect", { app: a.id }), { "aria-label": t("Disconnect {name}", { name: a.name }) })),
    h("label", { class: "tick" }, flip(t("Look in {name}", { name: a.name }), a.on, () => act("toggle_app", { app: a.id }))));
}
const KINDS = ["Study", "Coding practice", "Code", "Planning", "Writing and email"];
/** Every app, by kind. Typing hides what doesn't match, without redrawing, so the box keeps its place. */
function appList(m) {
  const groups = KINDS.map((kind) => {
    const rows = S.apps.filter((a) => a.kind === kind).map((a) => [`${a.name} ${kind} ${a.sees} ${t(kind)} ${t(seen(a))}`.toLowerCase(), appRow(m, a)]);
    return { rows, el: h("div", { class: "group" }, h("h4", {}, t(kind)), rows.map(([, row]) => row)) };
  });
  const none = h("div", { class: "mut", role: "status" }, t("No app matches that."));
  const sift = (text) => {
    const words = (ui.find[m.id] = text).toLowerCase().split(/\s+/);
    for (const { rows, el } of groups) {
      for (const [about, row] of rows) row.hidden = !words.every((w) => about.includes(w));
      el.hidden = rows.every(([, row]) => row.hidden);
    }
    none.hidden = groups.some((g) => !g.el.hidden);
  };
  const box = h("input", { class: "field", type: "search", "aria-label": t("Search apps"), placeholder: t("Search apps"), autocomplete: "off", spellcheck: "false", value: ui.find[m.id] ?? "", oninput: (e) => sift(e.target.value), onkeydown: (e) => { if (e.key === "Enter") e.preventDefault(); } });
  sift(ui.find[m.id] ?? "");
  return h("div", { class: "card pad apps" }, box, groups.map((g) => g.el), none);
}
function connectCard(m, app) {
  const field = (name, label, extra = {}) => h("input", { class: "field", "aria-label": t(label), placeholder: t(label), autocomplete: "off", autocapitalize: "none", spellcheck: "false", value: ui.given[name] ?? "", oninput: (e) => { ui.given[name] = e.target.value; }, ...extra });
  const small = (...text) => h("div", { class: "mut" }, ...text);
  const secret = { type: "password", autocomplete: "new-password" };
  const connect = async (given) => {
    ui.signing = true;
    render();
    const done = await act("connect", { app: app.id, given });
    ui.signing = false;
    if (done) { ui.connect[m.id] = ""; ui.given = {}; }
    render();
  };
  const described = ({ steps, link, fields, note }) => [
    h("div", {}, t(steps)), link && out(t(link[0]), link[1]),
    ...fields.map((f) => field(f.name, f.label, f.secret ? secret : {})), note && small(t(note)),
  ];
  const parts = app.form ? described(app.form) : {
    gmail: () => [
      h("div", {}, t("Make an app password for Karma in your Google Account, then paste it here. Your account needs 2-Step Verification for this.")),
      out(t("Open Google's app passwords"), "https://myaccount.google.com/apppasswords"),
      field("address", "Gmail address", { type: "email" }), field("password", "App password, 16 letters", secret),
      small(t("Karma opens only your Sent folder, and only to read. The app password itself could do more, so it stays on this laptop, and you can remove it in your Google Account at any time.")),
    ],
    github: () => [
      app.gh && h("div", { class: "stack" }, h("div", {}, t("This laptop has GitHub's gh command. If you're signed in there, Karma can use that. It could do more than read, but Karma only reads.")), h("div", { class: "row" }, pill(t("Use my gh sign-in"), () => connect({ gh: true }), true, { disabled: ui.signing }))),
      h("div", {}, app.gh ? t("Or make a token that can only read, and paste it here.") : t("Make a token that can only read, and paste it here.")),
      out(t("Make a read-only token on GitHub"), TOKEN),
      small(t('Under "Repository access", pick the repositories you work in.')),
      field("token", "GitHub token", secret), small(t("It's saved only on this laptop.")),
    ],
    moodle: () => [
      h("div", {}, t("Sign in the way you do in Moodle's own app.")),
      field("site", "Moodle address, such as moodle.college.edu", { type: "url", inputmode: "url" }), field("user", "Username"), field("password", "Password", secret),
      small(t("Karma swaps your password for a key and doesn't keep it. If your college signs you in through Google or a page of its own, this won't work.")),
    ],
  }[app.id]();
  return h("form", { class: "card pad", novalidate: true, onsubmit: (e) => { e.preventDefault(); if (!ui.signing) connect({ ...ui.given }); } },
    h("h2", {}, t("Connect {name}", { name: app.name })), parts, m === PLUGINS && trouble(),
    h("div", { class: "row" }, h("button", { type: "submit", class: app.gh ? "pill" : "pill main", disabled: ui.signing }, ui.signing ? t("Connecting") : t("Connect")), pill(t("Cancel"), () => openApp(m, ""), false, { disabled: ui.signing })));
}

/* ---------- key and folders ---------- */

async function browse(path) {
  const response = await fetch("/api/folders" + (path ? `?path=${encodeURIComponent(path)}` : ""));
  ui.browse = await response.json();
  render(true);
}
function keyCard() {
  const input = h("input", { class: "field", type: "password", "aria-label": t("Sarvam API key"), placeholder: t("Sarvam API key"), autocomplete: "off" });
  return h("form", { class: "card pad", onsubmit: async (e) => { e.preventDefault(); if (await act("key", { key: input.value })) input.value = ""; } },
    input, h("div", { class: "mut" }, t("It's saved only on this laptop.")), h("div", { class: "row" }, h("button", { type: "submit", class: "pill main" }, t("Save key"))));
}
/** `bare` leaves the buttons to whoever shows it. */
function folderCard(bare = false) {
  ui.picked ??= new Map(S.folders.map((f) => [f.path, f.label]));
  if (!ui.browse) { browse(); return h("div", { class: "card pad mut" }, t("Looking for your folders")); }
  const b = ui.browse, n = ui.picked.size;
  const flip = (f) => { ui.picked.has(f.path) ? ui.picked.delete(f.path) : ui.picked.set(f.path, `${b.label}/${f.name}`); render(true); };
  return h("div", { class: "card pad" },
    h("div", { class: "edit" }, h("h2", {}, b.home ? t("Your home folder") : b.label), !b.home && link(t("Back"), () => browse(b.up))),
    h("div", { class: "scroll" }, b.folders.length ? b.folders.map((f) => h("div", { class: "folder line" },
      h("label", { class: "pick" }, h("input", { type: "checkbox", checked: ui.picked.has(f.path), onchange: () => flip(f) }), h("span", {}, f.name)),
      h("button", { type: "button", class: "icon", "aria-label": t("Open {name}", { name: f.name }), onclick: () => browse(f.path) }, icon(ICONS.right, 18))))
      : h("div", { class: "mut" }, t("No folders in here."))),
    n > 0 && h("div", { class: "mut" }, t("Picked: {names}", { names: [...ui.picked.values()].join(", ") })),
    !bare && h("div", { class: "row" }, pill(n === 1 ? t("Watch this folder") : n ? t("Watch these {n} folders", { n }) : t("Pick at least one"), async () => {
      if (!(await act("folders", { paths: [...ui.picked.keys()] }))) return;
      ui.adding = ui.picked = ui.browse = null;
      render();
    }, true, { disabled: !n }), pill(t("Cancel"), () => { ui.adding = ui.picked = ui.browse = null; render(); })));
}
const keyAsk = (text) => talk(S.rejected ? t("Paste another API key to keep going.") : text, keyCard());

/* ---------- the thread ---------- */

/** The little Markdown a reply uses, built as elements so that nothing in it can run. Addresses stay plain text. */
function rich(text) {
  const inline = (line) => line.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, "$1 ($2)").split(/(`[^`]+`|\*\*[^*]+\*\*)/).map((part) =>
    part.startsWith("`") && part.length > 2 ? h("code", {}, part.slice(1, -1)) : part.startsWith("**") && part.length > 4 ? h("b", {}, part.slice(2, -2)) : part);
  const out = [];
  let list = null, para = null, code = null;
  for (const line of text.split("\n")) {
    if (/^\s*```/.test(line)) { code = code ? null : h("code"); if (code) out.push(h("pre", {}, code)); list = para = null; continue; }
    if (code) { code.append(`${line}\n`); continue; }
    const item = line.match(/^\s*(?:([-*•])|\d+[.)])\s+(.*)/), head = line.match(/^\s*#{1,6}\s+(.*)/);
    if (item) {
      const tag = item[1] ? "UL" : "OL";
      if (list?.tagName !== tag) out.push((list = h(tag.toLowerCase(), tag === "OL" ? { start: parseInt(line, 10) } : {})));
      list.append(h("li", {}, inline(item[2])));
      para = null;
    } else if (head) { out.push(h("h3", {}, inline(head[1]))); list = para = null; }
    else if (!line.trim()) list = para = null;
    else {
      if (para) para.append(h("br")); else out.push((para = h("p")));
      para.append(...inline(line).filter(Boolean));
      list = null;
    }
  }
  return h("div", { class: "md" }, out);
}
const reply = (m) => h("div", { class: "karma stack" }, rich(m.text),
  m.sources && h("div", { class: "row" }, m.sources.map((s) => h("a", { class: "pill glass source", href: s.url, target: "_blank", rel: "noreferrer noopener", title: s.url }, new URL(s.url).hostname.replace(/^www\./, "")))));
const talk = (text, card, error) => h("div", { class: `karma stack${error ? " error" : ""}` }, text && h("p", {}, text), card);
/** Why the microphone didn't start, and which button to press again once that's sorted out. */
export const micTrouble = (error, again) => error.name === "NotFoundError"
  ? { text: t("I can't find a microphone"), hint: t("Plug one in or switch it on, then try again. You can always type instead."), again }
  : { text: t("I can't use the microphone yet"), hint: t("Allow it for Karma in your browser's site settings, then try again. You can always type instead."), again };
const micCard = ({ text, hint, again }) => h("div", { class: "card alert" },
  h("span", { class: "badge" }, icon(ICONS.mute, 22, { "stroke-width": 1.8 })),
  h("div", {}, h("h2", {}, text), h("div", { class: "mut" }, hint), pill(t("Try again"), () => { notice(""); $(again).click(); })),
  cross(t("Dismiss"), () => notice("")));
const tries = (send, ...texts) => h("div", { class: "row" }, texts.map((x) => pill(x, () => send(x), false, { disabled: S.busy })));
const HELP = () => [
  ["I tell you what matters", "Each morning, and before something is due. I also look for things you left open in your notes."],
  ["I tick it off, with proof", "A file you saved or a commit has to show it's done. If I'm not sure, I ask."],
  ["I can draft what's missing", "Once part of a task is done. It goes in your file only when you tap Add, or clearly say yes out loud."],
  canRecord && ["You can just talk", "Tap the wave beside the mic, and cut in whenever you like."],
  ["I only look where you let me", "In the folders you pick, and in the apps you connect. For anything else, open the task and tap Mark done."],
].filter(Boolean).map((pair) => pair.map((x) => t(x)));
const reasons = (m) => m.advice && h("div", { class: "mut" }, `${m.advice} ${m.seen ? t("I saw {what}", { what: m.seen }) : ""}`);
const answers = (m) => h("div", { class: "row" }, pill(t("Yes, it's done"), () => act("answer", { message: m.id, yes: true }), m.lean !== ""), pill(t("Not yet"), () => act("answer", { message: m.id, yes: false })));
export function build(m) {
  if (m.role === "user") return h("div", { class: "me" }, h("span", {}, m.text));
  if (m.rich) return reply(m);
  const task = m.task && S.tasks.find((t) => t.id === m.task);
  switch (m.kind) {
    case "draft": return talk(m.text, draftCard(m));
    case "list": return talk(m.text, listCard(m));
    case "task": return talk(m.text, task ? h("div", { class: "card" }, taskRow(task, m.id, m.open)) : S.removed?.id === m.task && h("div", { class: "card" }, removedRow()));
    case "finished": return talk(m.text, h("div", { class: "stack" }, fullBloom(task), task && h("div", { class: "card" }, taskRow(task, m.id))));
    case "suggestion": return talk(m.text, suggestionCard(m));
    case "ask": return talk(m.text, m.answer ? h("div", { class: "mut" }, m.answer) : task && h("div", { class: "stack" }, reasons(m), answers(m)));
    case "memory": return talk(m.text, memoryNote(m));
    case "brief": return talk(m.text, briefCard());
    case "noticed": return talk(m.text, roomy.matches ? S.noticed.length > 0 && h("div", { class: "mut" }, t("They're on the left.")) : looseCard());
    case "log": return talk(m.text, logCard());
    case "sent": return talk(m.text, sentCard());
    case "places": return talk(m.text, placesCard(m));
    case "due": return talk(m.text, dueCard());
    case "examples": return talk(m.text, !roomy.matches && tries(addTask, t("Update my resume"), t("Finish my README"))); // the board has some too
    case "help": return talk(m.text, h("div", { class: "stack" },
      h("div", { class: "card pad" }, HELP().map(([what, more]) => h("div", {}, h("b", {}, what), h("div", { class: "mut" }, more)))),
      S.started && tries(say, t("What's new?"), t("What's on my list?"), S.due.length ? t("What's due?") : t("Connect an app"))));
    default: return talk(m.text, null, m.error);
  }
}
export function depends(m) {
  // Whatever this message draws from. It is redrawn only when this changes, so typing is never interrupted.
  const own = Object.entries(ui.open).filter(([k]) => k.startsWith(m.id));
  const edits = editing(m.id);
  if (m.kind === "memory") return [m, S.memory.some((x) => x.id === m.memory)];
  if (m.kind === "draft") return [m, ui.lines[m.id]?.checks.length];
  if (m.kind === "list") return [m, S.tasks, S.first?.task, S.removed, S.busy, own, edits];
  if (["task", "finished", "ask"].includes(m.kind)) return [m, S.tasks.find((t) => t.id === m.task), S.removed, S.busy, own, edits];
  if (m.kind === "suggestion") return [m, S.suggestions[m.suggestion], ui.editing["s" + m.suggestion] === undefined];
  if (m.kind === "help") return [m, S.started, !!S.due.length, S.busy];
  if (m.kind === "due") return [m, S.due];
  if (m.kind === "brief") return [m, S.first, S.first && S.tasks.find((t) => t.id === S.first.task), S.busy, roomy.matches || [S.due, S.noticed, looseShown()]];
  if (m.kind === "noticed") return [m, S.noticed, S.busy, roomy.matches];
  if (m.kind === "examples") return [m, roomy.matches, S.busy];
  if (m.kind === "log") return [m, S.log.at(-1)?.at];
  if (m.kind === "sent") return [m, S.sent.map((x) => x.id), ui.sent];
  if (m.kind === "places") return [m, placesFrom(m)];
  return m;
}
/* ---------- the first run: six steps, one for each petal ---------- */

const STEPS = ["Hello", "Key", "Folders", "Plugins", "Your day", "First task"]; // the last one is on the board
const settingUp = () => !!S && !S.started && S.local;
const stepSaved = () => { try { return Number(localStorage.getItem("karma-step")) || 0; } catch { return 0; } };
/** Where they are, though never past something Karma can't do without. */
const stepNow = () => Math.max(0, Math.min(ui.step ??= stepSaved(), !S.key ? 1 : !S.folders.length ? 2 : 4));
function go(step) {
  ui.step = step;
  try { localStorage.setItem("karma-step", step); } catch { /* private mode */ }
  ui.notice = "";
  ui.given = {};
  ui.connect[PLUGINS.id] = "";
  render(true);
}
/** The flower that fills as they go, with the name of each step at its petal. */
function petalMap(step, from, age) {
  const svg = flower(230, step / 6, from, age);
  svg.children[step].lastChild.setAttribute("fill-opacity", 0.4); // the one that's next
  return h("div", { class: "petals", role: "img", "aria-label": t("Step {n} of 6: {name}", { n: step + 1, name: t(STEPS[step]) }) }, svg,
    STEPS.map((name, k) => {
      const label = h("span", { class: k === step ? "now" : k < step ? "done" : "" }, t(name)), turn = k * Math.PI / 3;
      Object.assign(label.style, { left: `${50 + 66 * Math.sin(turn)}%`, top: `${50 - 60 * Math.cos(turn)}%` });
      return label;
    }));
}
/** What Karma does, shown once: they say it, they do it, it gets ticked. */
const sample = () => h("div", { class: "sample" },
  h("div", {}, h("b", {}, t("You say it")), h("div", { class: "me" }, h("span", {}, t("Update my resume with my new job")))),
  h("div", {}, h("b", {}, t("You do it")), h("div", { class: "page-bit" }, h("div", { class: "mut" }, "resume.md"), h("div", {}, t("Experience")), h("div", { class: "fresh" }, t("Engineer, Acme")), h("div", {}, t("Intern, Beta")))),
  h("div", {}, h("b", {}, t("I tick it off")), h("div", { class: "check" }, mark(true), h("div", {}, h("b", {}, t("Shows the new job")), h("div", { class: "mut" }, t('1 new line in {name}: "{line}"', { name: "resume.md", line: t("Engineer, Acme") }))))));
const FIRST = [
  () => !S.picked ? { title: t("What is your main language?"), show: languageAsk() } : ({ title: t("The to-do list you never have to update"), about: t("Tell me what you need to do, then just do it. I look at the work itself and tick it off, with proof."),
    show: h("div", { class: "stack" }, sample(), languagePick()), next: t("Set me up"), then: () => go(1) }),
  () => {
    const typed = () => !!(ui.given.key ?? "").trim();
    const save = async () => {
      if (!typed()) return S.key && go(2);
      if (ui.saving) return;
      ui.saving = true;
      render();
      const done = await act("key", { key: ui.given.key.trim() });
      ui.saving = false;
      if (done) go(2); else render(true);
    };
    const field = h("input", { class: "field", type: "password", "aria-label": t("Sarvam API key"), placeholder: S.key ? t("Paste another key to use that instead") : t("Paste your Sarvam API key"), autocomplete: "off", spellcheck: "false", value: ui.given.key ?? "",
      oninput: () => { ui.given.key = field.value; const next = $("next"); if (next) next.disabled = !typed() && !S.key; }, onkeydown: (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); save(); } } });
    return { title: S.key ? t("Your key is in place") : t("Give me a key to think with"), about: t("I use Sarvam's models to understand your tasks and judge your work. They run on your own Sarvam account and its credits."),
      show: h("div", { class: "stack" }, !S.key && out(t("Get a key from Sarvam"), "https://indus.sarvam.ai/"), field, h("div", { class: "mut" }, t("It's saved only on this laptop."))),
      next: ui.saving ? t("Checking the key") : t("Continue"), ready: !ui.saving && (S.key || typed()), then: save };
  },
  () => ({ title: t("Where may I look?"), about: t("Pick the folders you work in. I see nothing outside them. While I watch a task, I send Sarvam the text of files that change there. I skip files that look like secrets, and blank out keys I recognise."),
    show: folderCard(true),
    next: t("Continue"), ready: ui.picked?.size > 0, then: async () => { if (await act("folders", { paths: [...ui.picked.keys()] })) { ui.picked = ui.browse = null; go(3); } } }),
  () => {
    const form = connecting(PLUGINS), some = S.apps.some((a) => a.connected);
    return { title: t("Do you finish things in apps too?"), about: !form && t("Connect the ones you use, and I can tick off what you do there. I only ever read from them."),
      show: placesCard(PLUGINS), next: !form && (some ? t("Continue") : t("Skip for now")), then: () => go(4) };
  },
  () => ({ title: t("When should I speak up?"), about: t("I send no reminders between 10 at night and 8 in the morning. You can change all of this later in Settings."), show: PAGES.general.draw(), next: t("Start watching"), then: () => act("begin") }),
];
let stepDrawn = -1, stepFrom = 6, stepAt = -Infinity;
function drawSetup() {
  const step = stepNow(), moved = step !== stepDrawn;
  if (moved) {
    stepFrom = stepDrawn < 0 ? 6 : stepDrawn;
    stepAt = performance.now();
    stepDrawn = step;
    delete panes.step;
    $("petals").replaceChildren(petalMap(step, stepFrom, 0));
  }
  pane("step", [step, S.lang, S.picked, S.key, S.apps, S.brief, S.notify, S.login, S.icon, offline, ui.notice, ui.saving, step === 3 && placesFrom(PLUGINS), step === 2 && [ui.browse?.path, [...(ui.picked?.keys() ?? [])]]], () => {
    const { title, about, show, next, ready = true, then } = FIRST[step]();
    return h("div", { class: "step page" }, h("div", { class: "step-body" }, h("h2", { tabindex: -1 }, title), about && h("p", { class: "mut" }, about), show, !(step === 3 && !next) && trouble()),
      next && h("div", { class: "step-foot" }, step > 0 && pill(t("Back"), () => go(step - 1)), h("span", {}), pill(next, then, true, { id: "next", disabled: !ready })));
  });
  if (moved && stepFrom < 6) $("step").querySelector("h2").focus({ preventScroll: true });
}
/** Set up: the flower carries on over to the board, where its last petal waits. */
function land() {
  stepDrawn = -1;
  try { localStorage.removeItem("karma-step"); } catch { /* private mode */ }
  const change = () => { ready = false; render(); ($("board").querySelector(".adder .field") ?? $("message")).focus(); };
  if (still.matches || document.hidden || !document.startViewTransition) return change();
  document.startViewTransition(change).ready.catch(() => {});
}
const elsewhere = () => [["w1", talk(t("Hi, I'm Karma, the to-do list you never have to update."))], ["w2", talk(t("Finish setting me up on your laptop, then come back here."))]];

let bloomed; // when the last petal opened, with their first task
/** What to do next, for someone new, until Karma has ticked something off for them. */
function guide() {
  const done = () => act("guide"), task = S.tasks[0];
  bloomed ??= S.guide === "work" && panes.board ? performance.now() : -Infinity;
  const whole = () => flower(44, 1, 5, performance.now() - bloomed);
  if (S.guide === "work" && task) return h("div", { class: "card guide" }, whole(), h("div", {}, h("b", {}, t("Now just do it")),
    h("div", { class: "mut" }, task.drafts ? t("{open}, make a start and save. A few seconds after you stop, I look at it and tick what's done.", { open: task.file ? t("Open {name}", { name: task.file }) : t("Open a file for it") })
      : t("Do it in {where}, the way you always do. I look there every few minutes and tick what's done.", { where: task.where }))), cross(t("Hide this"), done));
  if (S.guide === "tick") return h("div", { class: "card guide" }, whole(), h("div", {}, h("b", {}, t("That was your first tick")),
    h("div", { class: "mut" }, t("You did the work and never touched the list. That's all there is to it.") + (S.brief ? " " + t("Your first brief comes tomorrow at {time}.", { time: clock(S.brief) }) : "")),
    h("div", { class: "row" }, pill(t("Add another task"), () => { done(); $("message").focus(); }),
      S.local && !S.apps.some((a) => a.connected) && pill(t("Connect a plugin"), () => { done(); openPanel("plugins"); }),
      canRecord && pill(t("Talk with me"), () => { done(); $("talk").click(); }))), cross(t("Hide this"), done));
  return null;
}

/* ---------- on a computer: the list and the places beside the thread ---------- */

const roomy = matchMedia("(min-width: 900px) and (min-height: 480px)"), roomier = matchMedia("(min-width: 1140px)"); // a phone on its side is wide too, but not tall
let undone, fresh; // a deletion that's no news here any more, and one that still is
const onlyTasks = () => !!S?.started && !roomy.matches && ui.view === "tasks"; // on a phone the list takes the place of the thread

/** On a phone, go to the thread or to the list. */
function look(view) {
  if (roomy.matches || ui.view === view) return;
  if (view === "tasks") look.left = below() < 40 ? null : thread.scrollTop;
  ui.view = view;
  for (const m of S.needs) if (drawn.has(m.id)) drawn.get(m.id).sig = ""; // it may have been changed in the other one
  delete panes.board;
  render();
  if (view === "chat") thread.scrollTop = look.left ?? thread.scrollHeight;
}
/** What needs an answer is on the board when that's on screen, and the thread only points there, so nothing is asked twice. */
const onBoard = (m) => roomy.matches && S.needs.some((n) => n.id === m.id);
const pointer = (m) => talk(m.text, link(t("Answer at the top of your list"), () => {
  const row = rowIn($("board"), `need${m.id}`);
  row?.scrollIntoView({ block: "nearest", behavior: moves() ? "smooth" : "auto" });
  (row?.querySelector(".pill.main:enabled") ?? (row && controls(row)[0]))?.focus({ preventScroll: true });
}));

/** The task to start with, in full. The others are rows that open. */
function plot(task) {
  const key = `board:${task.id}`, edits = ui.editing[key], next = task.checks.find((c) => !c.met), { from, age } = growth(task), first = S.first?.task === task.id && !edits;
  return h("article", { class: "plot", "data-row": key }, flower(92, task.met / task.checks.length, from, age),
    h("div", { class: "about" }, first && S.tasks.filter(isOpenTask).length > 1 && h("div", { class: "tag" }, t("Start here")),
      !edits && [h("h3", {}, task.name), h("div", { class: task.late ? "mut late" : "mut" }, task.status)],
      edits ? editor(task, key, edits) : [
        ...task.checks.map((check) => checkLine(task, check)),
        first && h("div", { class: "start" }, firstRow(task)),
        h("div", { class: "foot" }, looking(task), h("div", { class: "row" },
          !first && next && shows(task, glass),
          !(first && S.first.draft) && next && task.drafts && glass(t("Draft it for me"), () => act("draft", { task: task.id, check: next.id }), { disabled: S.busy }),
          glass(t("Edit"), () => startEdit(task, key), { "aria-label": t("Edit {name}", { name: task.name }) }),
          glass(t("Delete"), () => act("delete", { task: task.id }), { "aria-label": t("Delete {name}", { name: task.name }) })))]));
}
/** Something that waits for an answer: a plan to agree to, a question, or a draft to look at. */
function need(m, title = true) {
  if (m.kind === "draft") return h("div", { "data-row": `need${m.id}` }, draftCard(m, "need", title));
  if (m.kind === "suggestion") return h("div", { "data-row": `need${m.id}` }, suggestionCard(m, "need"));
  const task = S.tasks.find((t) => t.id === m.task), check = task?.checks.find((c) => c.id === m.check);
  return h("div", { class: "need", "data-row": `need${m.id}` }, h("b", {}, t('Is "{check}" done?', { check: check?.text })), h("div", { class: "mut" }, t('For "{task}".', { task: task?.name }), " ", m.advice), m.seen && h("div", { class: "seen" }, t("I saw {what}", { what: m.seen })), answers(m));
}
const many = (n, one, more) => t(n === 1 ? one : more, { n });
/** What Karma is doing this moment, or the last thing it did. */
function nowLine() {
  const last = S.log.at(-1);
  return S.doing ? `${S.doing}` : S.paused ? t("Paused. I'm not looking at anything.") : last ? `${did(last)}, ${dayName(last.at) === t("Today") ? "" : `${dayName(last.at).toLowerCase()} `}${time(last.at)}` : t("I'm watching. You'll see here what I do.");
}
/** This month, with the days that are over crossed off. Weeks start on Monday. */
function calendar() {
  const now = new Date(), year = now.getFullYear(), month = now.getMonth(), today = now.getDate();
  const gap = (new Date(year, month, 1).getDay() + 6) % 7, days = new Date(year, month + 1, 0).getDate();
  const title = now.toLocaleDateString(locale(), { month: "long", year: "numeric" });
  return h("div", { class: "calendar", role: "group", "aria-label": t("{month}. Today is the {day}.", { month: title, day: today }) }, h("b", {}, title),
    h("div", { class: "month", "aria-hidden": "true" }, Array.from({ length: 7 }, (_, i) => h("small", {}, new Date(2026, 0, 5 + i).toLocaleDateString(lang === "en" ? "en" : `${lang}-IN`, { weekday: "narrow" }))), Array.from({ length: gap }, () => h("span")),
      Array.from({ length: days }, (_, i) => h("span", { class: i + 1 < today ? "over" : i + 1 === today ? "today" : "" }, String(i + 1)))));
}
/** Somewhere to type a task. It becomes a plan straight away, without the chat deciding whether it is one. */
function adder(label) {
  const add = async () => {
    const text = ui.first.trim();
    if (!text || S.busy || !(await addTask(text))) return; // what they typed stays if it didn't get through
    ui.first = "";
    ui.typing = false;
    if (panes.board) panes.board.sig = "";
    render();
  };
  const field = h("input", { class: "field", type: "text", "aria-label": label, placeholder: t("Such as: finish my lab report by Friday"), maxlength: 600, autocomplete: "off", value: ui.first, disabled: S.busy, oninput: () => { ui.first = field.value; },
    onkeydown: (e) => { if (e.key === "Escape" && ui.typing) { ui.typing = false; render(); } } });
  return h("form", { class: "adder", "data-row": "adder", onsubmit: (e) => { e.preventDefault(); add(); } }, field, h("button", { type: "submit", class: "pill main", disabled: S.busy }, t("Add it")));
}
const startTyping = () => { ui.typing = true; render(); $("board").querySelector(".adder .field")?.focus(); };
function board() {
  const { open, done } = inOrder(), gone = S.removed && S.removed.id !== undone ? S.removed : null;
  const waits = S.due.filter((d) => !d.added), few = ui.allDone ? done : done.slice(0, 6), needs = S.needs;
  const nothing = !open.length && !done.length, empty = !open.length && !needs.length, bare = empty && !done.length && !waits.length && !S.noticed.length && !gone;
  const fresh = nothing && needs.every((m) => m.kind === "draft") && ["task", "plan"].includes(S.guide) && S.guide; // their very first task, the last petal
  if (fresh) return h("div", { class: bare ? "sheet bare" : "sheet" }, h("div", { class: "idle" }, flower(150, 5 / 6)),
    h("h2", { tabindex: -1 }, fresh === "plan" ? t("Does this look right?") : S.busy ? t("One moment") : t("What do you want to get done first?")),
    h("p", { class: "mut" }, fresh === "plan" ? t("This is what I'll look for. Change anything that's off, then press Looks right.") : S.busy ? t("I'm working out how to tell when it's done.")
      : t("Pick something real that you can start today. I'll work out how to tell when it's done.")),
    fresh === "plan" && h("div", { class: "needs" }, needs.map((m) => need(m, false))),
    fresh === "task" && adder(t("Your first task")),
    fresh === "task" && !S.busy && tries(addTask, t("Update my resume"), t("Finish my report by Friday")),
    S.noticed.length > 0 && !S.busy && fresh === "task" && h("div", { class: "part" }, h("h3", { class: "soft" }, t("Or start with something still open in your notes")), S.noticed.map(looseRow)));
  return h("div", { class: bare ? "sheet bare" : "sheet" },
    empty && h("div", { class: "top" }, h("div", { class: "idle" }, flower(150, done.length ? 1 : 0)), calendar()),
    h("h2", { tabindex: -1 }, needs.length ? many(needs.length, "One thing needs you", "{n} things need you") : open.length ? many(open.length, "One thing to do", "{n} things to do") : done.length ? t("All done") : t("What do you want to get done?")),
    empty ? h("p", { class: "mut" }, t("Tell me, then just do it. I look at the work itself, and tick it off when I see the proof."))
      : h("p", { class: "mut now" }, h("i", {}), h("span", { id: "now" }, nowLine())),
    (!needs.length || S.guide === "tick") && guide(),
    empty && adder(t("Add a task")),
    empty && tries((text) => text === t("What can you do?") ? say(text) : addTask(text), t("Update my resume"), t("Finish my report by Friday"), t("What can you do?")),
    needs.length > 0 && h("div", { class: "needs" }, needs.map((m) => need(m))),
    needs.length > 0 && open.length > 0 && h("h3", { class: "soft gap" }, many(open.length, "One thing to do", "{n} things to do")),
    gone && !hadIn("open", gone) && !hadIn("done", gone) && removedRow(),
    listed("open", open, (task) => S.first?.task === task.id ? plot(task) : taskRow(task, `board:${task.id}`), gone),
    !empty && (ui.typing ? adder(t("Add a task")) : h("button", { type: "button", class: "line add", "data-row": "adder", onclick: startTyping }, icon(ICONS.plus, 22, { "stroke-width": 1.8 }), t("Add a task"))),
    S.noticed.length > 0 && h("div", { class: "part" }, h("h3", { class: "soft" }, t("Still open in your notes and email")), S.noticed.map(looseRow)),
    waits.length > 0 && h("div", { class: "part" }, h("h3", { class: "soft" }, t("Waiting in your apps")), waits.map(dueRow)),
    (done.length > 0 || gone?.done) && h("div", { class: "part finished" }, h("h3", { class: "soft" }, t("Finished")), listed("done", few, (task) => taskRow(task, `board:${task.id}`), gone),
      few.length < done.length && link(t("Show all {n}", { n: done.length }), () => { ui.allDone = true; render(); })));
}
const lately = () => S.log.filter((e) => e.kind !== "watch").slice(-3).reverse(); // they know what they added themselves
function side() {
  const on = S.apps.filter((a) => a.connected), wrong = on.find((a) => a.trouble);
  return h("div", { class: "places" }, h("h2", { class: "soft" }, t("Where I look")),
    S.folders.map((f) => h("label", { class: "pick" }, icon(ICONS.folder, 20, { "stroke-width": 1.7 }), h("span", {}, f.label, f.full && h("span", { class: "mut" }, t("Too many files to follow the deepest ones"))),
      flip(t("Look in {name}", { name: f.label }), f.on, () => act("toggle_folder", { path: f.path })))),
    S.local && h("button", { type: "button", class: "pick add", onclick: () => { openPanel("folders"); pickFolders(FOLDERS.id); } }, icon(ICONS.plus, 20, { "stroke-width": 1.7 }), t("Add a folder")),
    h("button", { type: "button", class: "pick", onclick: () => openPanel("plugins") }, icon(ICONS.plug, 20, { "stroke-width": 1.7 }),
      h("span", {}, t("Plugins"), h("span", { class: wrong ? "mut late" : "mut" }, wrong ? wrong.trouble : on.map((a) => a.on ? a.name : t("{name} (off)", { name: a.name })).join(", ") || t("None connected yet"))), icon(ICONS.right, 16)),
    lately().length > 0 && h("div", { class: "lately" }, h("header", {}, h("h2", { class: "soft" }, t("Lately")), link(t("See more"), () => say(t("What have you done lately?")))), lately().map((e) => h("div", {}, did(e), h("time", { class: "mut" }, dayName(e.at) === t("Today") ? time(e.at) : dayName(e.at))))));
}
/** The language of the screen and of what Karma writes. */
function languagePick() {
  const pick = h("select", { "aria-label": t("Language"), onchange: () => act("language", { code: pick.value }) }, Object.entries(S.languages).map(([code, name]) => h("option", { value: code, lang: code }, name)));
  pick.value = S.lang;
  return setting(t("Language"), t("For this screen and everything I write"), pick);
}
/** The first thing anyone sees: which language to use. Each is named as its own speakers write it. */
const languageAsk = () => h("div", { class: "row", role: "group", "aria-label": t("Language") }, Object.entries(S.languages).map(([code, name]) =>
    pill(name, () => act("language", { code }), false, { lang: code })));
/** When Karma gives its daily brief. A time that was said in the conversation joins the choices. */
const clock = (at) => new Date(2026, 0, 1, ...at.split(":")).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
function briefPick() {
  const times = [...new Set(["06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "18:00", "21:00", S.brief].filter(Boolean))].sort();
  const pick = h("select", { "aria-label": t("Daily brief"), onchange: () => act("brief", { at: pick.value }) }, h("option", { value: "" }, t("Off")), times.map((at) => h("option", { value: at }, clock(at))));
  pick.value = S.brief;
  return setting(t("Daily brief"), t("What's due, what needs you, and where to start"), pick);
}
const panes = {};
function pane(id, sources, make) {
  const sig = JSON.stringify(sources), now = panes[id];
  if (now?.sig === sig || midWord(now?.node)) return;
  const node = make(), focus = keepFocus(now?.node); // these redraw as a whole
  if (now) replace(now.node, node); else $(id).replaceChildren(node);
  panes[id] = { sig, node };
  focus(node);
}
function spread() {
  const wide = roomy.matches && S.started, own = Object.entries(ui.open).filter(([k]) => k.startsWith("board:"));
  $("app").classList.toggle("wide", wide);
  $("app").classList.toggle("tasks", onlyTasks());
  if (onlyTasks()) $("board").setAttribute("role", "main"); else $("board").removeAttribute("role"); // the thread is, whenever it's there
  $("views").hidden = roomy.matches || !S.started;
  for (const [id, view, name] of [["to-chat", "chat", "Chat"], ["to-tasks", "tasks", "Tasks"]]) {
    $(id).firstChild.textContent = t(name);
    if (ui.view === view) $(id).setAttribute("aria-current", "page"); else $(id).removeAttribute("aria-current");
  }
  $("waiting").hidden = !S.needs.length;
  $("waiting").textContent = S.needs.length;
  $("waiting").setAttribute("aria-label", many(S.needs.length, "One thing needs you", "{n} things need you"));
  $("app").classList.toggle("setting", settingUp());
  $("setup").hidden = !settingUp();
  $("composer").hidden = !S.started;
  if (settingUp()) drawSetup();
  const gone = S.removed?.id ?? "";
  undone ??= gone;
  if (!gone) undone = fresh = "";
  else if (gone !== undone && gone !== fresh) {
    fresh = gone;
    const settle = () => { if (fresh !== gone) return; if (rowIn($("board"), "removed")?.matches(":hover, :focus-within")) return setTimeout(settle, 5000); undone = gone; render(); };
    setTimeout(settle, 30000);
  }
  if (!wide && !onlyTasks()) return;
  pane("board", [new Date().toDateString(), S.tasks, gone !== undone && S.removed, S.busy, S.due, S.first, S.noticed, S.guide, S.guide === "tick" && S.brief, S.needs.map((m) => [m, S.suggestions[m.suggestion], ui.editing["s" + m.suggestion] === undefined, ui.lines[m.id]?.checks.length]), ui.allDone, ui.typing, own, editing("board:")], board);
  const plan = S.needs.find((m) => m.kind === "draft" && !plansSeen.has(m.id)); // they just typed it, so it comes into view
  if (plan && ready) rowIn($("board"), `need${plan.id}`)?.scrollIntoView({ block: "nearest", behavior: moves() ? "smooth" : "auto" });
  for (const m of S.needs) plansSeen.add(m.id);
  if ($("now")) relabel($("now"), nowLine());
  $("board").classList.toggle("busy", !!S.doing);
  if (roomier.matches) pane("side", [S.folders, S.apps, S.local, lately()], side);
}
const plansSeen = new Set();
for (const size of [roomy, roomier]) size.addEventListener("change", () => render(true));
$("to-chat").onclick = () => look("chat");
$("to-tasks").onclick = () => look("tasks");
$("live").addEventListener("close", () => { if (panes.board) panes.board.sig = ""; render(); }); // a plan may have been changed on the card there
let drawnOn = new Date().toDateString(); // the calendar moves on at midnight, even if nothing else happens
setInterval(() => { if (drawnOn !== new Date().toDateString()) { drawnOn = new Date().toDateString(); render(); } }, 60000);

/* ---------- the menu and the settings ---------- */

const menu = $("menu"), panel = $("panel");
menu.addEventListener("beforetoggle", (e) => {
  if (e.newState !== "open") return;
  const item = (text, d, onclick) => h("button", { type: "button", onclick: () => { menu.hidePopover(); onclick(); } }, icon(d, 20, { "stroke-width": 1.7 }), text);
  menu.replaceChildren(...[
    ...(S?.started ? [item(t("Settings"), ICONS.sliders, () => openPanel("general")), item(t("Memory"), ICONS.bookmark, () => openPanel("memory")), item(t("Plugins"), ICONS.plug, () => openPanel("plugins"))] : []),
    isDark() ? item(t("Light theme"), ICONS.sun, swapTheme) : item(t("Dark theme"), ICONS.moon, swapTheme),
    S?.local && item(t("Quit Karma"), ICONS.power, quit)].filter(Boolean));
  menu.firstChild.autofocus = true;
  const { right, bottom } = $("more").getBoundingClientRect();
  Object.assign(menu.style, { top: `${bottom + 4}px`, right: `${innerWidth - right}px` });
});
menu.addEventListener("keydown", (e) => {
  const step = { ArrowDown: 1, ArrowUp: -1 }[e.key], all = [...menu.children];
  if (!step) return;
  e.preventDefault();
  all.at((all.indexOf(document.activeElement) + step) % all.length).focus();
});
addEventListener("resize", () => menu.hidePopover());

const FOLDERS = { id: "folders" }, PLUGINS = { id: "plugins", app: "" }; // the same cards the thread has, on their own page
const setting = (name, more, control) => h("label", { class: "pick line" }, h("span", {}, h("b", {}, name), h("span", { class: "mut" }, more)), control);
const PAGES = {
  general: { name: "General", from: () => [S.brief, S.notify, S.login, S.icon, S.lang], draw: () => h("div", { class: "card pad" },
    languagePick(),
    briefPick(),
    S.local && S.notify.able && setting(t("Desktop notifications"), t("When I tick something off, need an answer or have a reminder"), flip(t("Desktop notifications"), S.notify.on, () => act("notify"))),
    S.local && setting(t("Start when I log in"), t("I start watching on my own, without opening a window"), flip(t("Start when I log in"), S.login, () => act("login"))),
    S.local && h("div", { class: "pick line" }, h("span", {}, h("b", {}, t("Karma's icon in your apps")), h("span", { class: "mut" }, t("Opens me like any other app, without a terminal"))), S.icon ? h("span", { class: "mut have" }, t("Added")) : glass(t("Add"), () => act("icon"), { "aria-label": t("Add Karma's icon to your apps") }))) },
  folders: { name: "Folders", about: "I see nothing outside these folders.", from: () => placesFrom(FOLDERS), draw: () => placesCard(FOLDERS) },
  memory: { name: "Memory", about: "What I remember about you. It stays on this laptop, and goes to Sarvam with your messages so I can use it.", from: () => [S.memory], draw: memoryList },
  plugins: { name: "Plugins", about: "Connect the apps you work in, and I can tick off what you finish there. I only ever read from them.", from: () => placesFrom(PLUGINS), draw: () => placesCard(PLUGINS) },
};
const trouble = () => (offline || ui.notice) && h("p", { class: "late", role: "alert" }, offline ? t("I can't reach Karma. Open it again, then try once more.") : ui.notice);
const tidyPanel = () => { ui.notice = ""; ui.given = {}; ui.connect[PLUGINS.id] = ""; if (ui.adding === FOLDERS.id) ui.adding = null; };
function openPanel(page) {
  tidyPanel();
  ui.page = page;
  delete panes["panel-body"]; // a new page just appears, only changes on the same one glide
  panel.replaceChildren(
    h("nav", { "aria-label": t("Settings") }, h("h2", { id: "panel-title" }, t("Settings")),
      h("div", {}, Object.entries(PAGES).map(([id, { name }]) => h("button", { type: "button", "aria-current": id === page && "page", autofocus: id === page, onclick: () => { openPanel(id); panel.querySelector("[aria-current]").focus(); } }, t(name))))),
    h("div", { id: "panel-body", class: "page", tabindex: -1 }),
    cross(t("Close settings"), () => panel.close()));
  if (!panel.open) panel.showModal();
  render();
}
function drawPanel() {
  if (!panel.open) return;
  const { name, about, from, draw } = PAGES[ui.page], form = ui.page === "plugins" && connecting(PLUGINS);
  pane("panel-body", [from(), S.local, offline, ui.notice], () => h("div", {}, h("h3", {}, t(name)), about && !form && h("p", { class: "mut" }, t(about)), draw(), !form && trouble()));
  if (!panel.contains(document.activeElement)) $("panel-body").focus({ preventScroll: true }); // the button that was pressed is gone
}
panel.addEventListener("close", () => { tidyPanel(); render(true); });
panel.addEventListener("pointerdown", (e) => { if (e.target === panel) panel.close(); }); // beside it

/** Chrome remembers how large Karma's window was. The first time on a computer, make sure that isn't the size of a phone. */
function stretch() {
  try {
    if (localStorage.getItem("karma-window") || matchMedia("(display-mode: browser)").matches || screen.availWidth < 1000 || !matchMedia("(pointer: fine)").matches) return;
    localStorage.setItem("karma-window", "set");
    if (innerWidth >= 900) return;
    const width = Math.min(1280, screen.availWidth), height = Math.min(840, screen.availHeight);
    resizeTo(width, height);
    moveTo(screen.availLeft + (screen.availWidth - width) / 2, screen.availTop + (screen.availHeight - height) / 2);
  } catch { /* private mode */ }
}
stretch();

/** Says why what they pressed did nothing, wherever on the screen they pressed it. Settings and the first steps say it themselves. */
function drawToast() {
  const quiet = panel.open || $("live").open || settingUp(), text = typeof ui.notice === "string" ? ui.notice : "";
  const down = S.local ? t("Karma isn't running. Open it again to carry on.") : t("I can't reach your laptop. It may be asleep or offline.");
  const show = quiet ? "" : offline ? (ui.failed ? `${t("That didn't go through.")} ${down}` : misses > 1 ? down : "") : text;
  const sig = show && `${show}${offline ? ui.failed : ""}`;
  if (drawToast.sig === sig) return;
  drawToast.sig = sig;
  $("toast").hidden = !show;
  $("toast").replaceChildren(...(show ? [h("span", { class: "grow" }, show), !offline && cross(t("Dismiss"), () => notice(""))].filter(Boolean) : []));
  if (show) glide($("toast"), { opacity: [0.2, 1], translate: ["0 -8px", "none"] }, { duration: 260 });
}

/* ---------- where the thread is ---------- */

let settled = null, placed = -1, news = false; // the rows from before the last exchange, where the thread was last put, and whether something came that they haven't seen
const below = () => thread.scrollHeight - thread.scrollTop - thread.clientHeight;
/** The way down, while there's more below. */
function drawLatest() {
  const far = below() > 120;
  if (!far) news = false;
  $("latest").hidden = !far;
  $("latest").classList.toggle("news", news);
  $("latest").lastChild.textContent = news ? t("New message") : "";
}
thread.addEventListener("scroll", drawLatest, { passive: true });
new ResizeObserver(drawLatest).observe(thread);
$("latest").append(icon(ICONS.down, 20), h("span"));
$("latest").onclick = () => { following++; thread.scrollTo({ top: thread.scrollHeight, behavior: moves() ? "smooth" : "auto" }); };

const drawn = new Map();
function render(force = false) {
  if (!S) { if (offline) $("status").textContent = t("Can't reach Karma"); return; }
  if (stepDrawn >= 0 && S.started) return land();
  spread();
  drawPanel();
  const rows = [];
  if (!S.started && !S.local) rows.push(...elsewhere().map(([key, node]) => [key, key, () => node]));
  const last = S.messages.at(-1)?.id;
  for (const m of S.messages) rows.push([m.id, JSON.stringify([onBoard(m), depends(m)]), () => onBoard(m) ? pointer(m) : build(m), m.role === "user"]);
  if (S.started && !S.key && S.local) rows.push(["key", `key${S.rejected}`, () => keyAsk(t("I need your Sarvam API key to keep going."))]);
  if (!roomy.matches && !S.needs.length && ["work", "tick"].includes(S.guide)) rows.push(["guide", JSON.stringify([S.guide, S.tasks[0]?.id, S.brief]), () => h("div", {}, guide())]);
  if (S.writing) rows.push(["writing", `writing${S.writing.length}`, () => reply({ text: S.writing })]);
  else if (S.busy) rows.push(["busy", `busy${S.doing}`, () => h("div", { class: "note working" }, S.doing || t("Thinking"))]);
  waiting().forEach((text, i) => rows.push([`q${i}`, text, () => h("div", { class: "me" }, h("span", {}, text)), true]));
  if (offline && waiting().length) rows.push(["qn", "qn", () => h("div", { class: "note" }, S.local ? t("I'll read this once Karma is running again.") : t("I'll add this when your laptop is back."))]);
  if (ui.notice?.again && !panel.open && !settingUp()) rows.push(["notice", JSON.stringify(ui.notice), () => h("div", { class: "karma" }, micCard(ui.notice))]);
  if (S.trouble && (S.key || !S.local)) rows.push(["trouble", S.trouble, () => talk(`${S.trouble} ${t("I'll keep trying.")}`, null, true)]);

  // Whoever is at the end stays there, and whoever scrolled up to read is left alone, unless they just said something.
  const answering = S.busy || S.writing || drawn.has("busy") || drawn.has("writing");
  const here = below() < 40 || (answering && Math.abs(thread.scrollTop - placed) < 2), sent = rows.some(([key, , , mine]) => mine && !drawn.has(key));
  const start = settled ? rows.find(([key, , , mine]) => !mine && !settled.has(key))?.[0] : last;
  const keep = new Set(rows.map(([key]) => key));
  const spots = new Map(moves() ? [...drawn].map(([key, { node }]) => [key, node.getBoundingClientRect()]) : []);
  for (const move of slides) move.cancel();
  slides.clear();
  const gone = [];
  for (const [key, old] of drawn) if (!keep.has(key)) {
    if (keys && old.node.contains(document.activeElement)) $("message").focus({ preventScroll: true });
    gone.push(vanish(old.node, spots.get(key)));
    drawn.delete(key);
  }
  let before = null, added = false;
  for (const [key, sig, make] of rows) {
    let now = drawn.get(key);
    if (!now || (now.sig !== sig && !midWord(now.node))) {
      const node = make(), focus = keepFocus(now?.node);
      if (now) replace(now.node, node); else added = true;
      now = { sig, node };
      drawn.set(key, now);
      focus(node);
    }
    const spot = before ? before.nextSibling : thread.firstChild;
    if (spot !== now.node) thread.insertBefore(now.node, spot);
    before = now.node;
  }
  if (before && (sent || (here && (added || S.writing || render.last !== last)))) {
    const end = rows.at(-1)[0];
    follow(() => { // looked up each time, as a reply is drawn anew while it's written
      const from = drawn.get(start)?.node, to = drawn.get(end)?.node;
      if (!to?.isConnected || !thread.clientHeight) return;
      const bottom = to.offsetTop + to.offsetHeight + 18 - thread.clientHeight;
      thread.scrollTop = from ? Math.min(bottom, from.offsetTop - 28) : bottom; // what doesn't fit is read from its start
      placed = thread.scrollTop;
    });
  } else if (added) news = true;
  if (!S.busy && !S.writing) settled = keep;
  render.last = last;
  drawToast();
  drawLatest();
  gone.forEach((place) => place?.());
  settle(rows, spots);

  const on = [...S.folders, ...S.apps].filter((x) => x.on).length;
  relabel($("status"), offline ? (S.local ? t("Karma isn't running") : t("Laptop asleep or offline"))
    : !S.started ? t("Not watching yet") : S.doing && !roomy.matches ? S.doing : S.paused ? t("Paused") : !on ? t("Not watching")
    : S.local ? t(on === 1 ? "Watching {n} place" : "Watching {n} places", { n: on }) : t("Laptop connected"));
  $("places").disabled = !S.started || offline || (roomy.matches && roomier.matches); // there the places are on screen already
  $("pause").hidden = !S.started;
  relabel($("pause"), S.paused ? t("Start again") : t("Pause"));
  $("talk").disabled = !S.started || !S.key || offline;
  ready = true;
  for (const run of after) run();
}
/** Something to say at the end of the thread: words, or trouble with the microphone. */
export function notice(what) { if (what) look("chat"); ui.notice = what; render(true); }

/* ---------- header and composer ---------- */

const system = matchMedia("(prefers-color-scheme: dark)");
const chosen = () => { try { return localStorage.getItem("karma-theme"); } catch { return null; } };
function theme() {
  const dark = (chosen() ?? (system.matches ? "dark" : "light")) === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}
function fadeTheme() {
  // Gradients can't be animated, so the whole old screen fades into the new one.
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return theme();
  document.startViewTransition(theme).ready.catch(() => {}); // cut short by a second click or a hidden window: the theme still changes
}
const isDark = () => document.documentElement.dataset.theme === "dark";
function swapTheme() {
  try { localStorage.setItem("karma-theme", isDark() ? "light" : "dark"); } catch { /* private mode */ }
  fadeTheme();
}
system.addEventListener("change", fadeTheme);
theme();
$("more").append(icon(ICONS.dots, 24, { "stroke-width": 3.4 }));
$("talk").append(h("span", {}, icon(ICONS.wave, 19, { "stroke-width": 2.2 })));
$("mic").append(icon(ICONS.mic, 20, { "stroke-width": 1.8 }));
$("send").append(h("span", {}, icon(ICONS.send, 17, { "stroke-width": 2.4 })));
$("pause").onclick = () => act("pause");
$("places").onclick = () => openPanel("folders");

const input = $("message");
const canRecord = window.isSecureContext && navigator.mediaDevices && window.MediaRecorder;
function buttons() {
  const typed = !!input.value.trim(), swapped = $("send").hidden === typed;
  $("send").hidden = !typed;
  $("mic").hidden = $("talk").hidden = typed || !canRecord;
  if (swapped) for (const id of typed ? ["send"] : ["mic", "talk"]) glide($(id), { opacity: [0, 1], transform: ["scale(.6)", "none"] }, { duration: 220 });
}
input.oninput = buttons;
buttons();
$("composer").onsubmit = (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text || !S) return;
  input.value = "";
  ui.notice = "";
  buttons();
  say(text);
};

document.addEventListener("keydown", (e) => { // on a computer you can just start typing
  if (roomy.matches && e.key.length === 1 && e.key !== " " && !e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest("input, textarea, select, dialog, #menu")) input.focus();
});

let recorder = null;
function hush(text) { input.placeholder = text; }
$("mic").onclick = async () => {
  if (recorder) { recorder.stop(); return; }
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch (error) { notice(micTrouble(error, "mic")); return; }
  if (ui.notice) notice("");
  const parts = [];
  recorder = new MediaRecorder(stream);
  const limit = setTimeout(() => recorder?.stop(), 28000); // Saaras takes up to 30 seconds at once
  recorder.ondataavailable = (e) => parts.push(e.data);
  recorder.onstop = async () => {
    clearTimeout(limit);
    stream.getTracks().forEach((t) => t.stop());
    const type = recorder.mimeType || "audio/webm";
    recorder = null;
    $("mic").setAttribute("aria-pressed", "false");
    hush(t("Writing that down"));
    try {
      const response = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": type }, body: new Blob(parts, { type }) });
      const body = await response.json();
      if (response.ok) input.value = body.text; else { ui.notice = body.error; render(true); }
    } catch { ui.notice = t("I couldn't reach your laptop."); render(true); }
    hush(t("Message Karma"));
    buttons();
    input.focus();
  };
  recorder.start();
  $("mic").setAttribute("aria-pressed", "true");
  hush(t("Listening. Tap the mic to stop"));
};

listen();
