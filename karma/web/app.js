const $ = (id) => document.getElementById(id);
const thread = $("thread");
export const PETAL = "M100 97C74 50 71 26 100 4C129 26 126 50 100 97Z";
export let S = null; // what the laptop last told us
export const after = []; // run after each redraw
let offline = false;
const ui = { first: "", open: {}, editing: {}, lines: {}, sent: {}, picked: null, browse: null, adding: null, notice: "", connect: {}, given: {}, signing: false, allDone: false, due: {} };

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
const time = (at) => new Date(at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const mark = (met) =>
  h("svg", { width: 24, height: 24, viewBox: "0 0 24 24", role: "img", "aria-label": met ? "Done" : "Not done yet" },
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

let following = 0;
function follow(step) {
  // Keeps something in view while it grows, until it's done or the person scrolls.
  const mine = ++following, end = performance.now() + (moves() ? 460 : 0);
  const tick = () => { if (mine !== following) return; step(); if (performance.now() < end) requestAnimationFrame(tick); };
  tick();
}
for (const event of ["wheel", "touchmove", "keydown"]) thread.addEventListener(event, () => { following++; }, { passive: true });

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
    render();
    return false;
  }
  const body = await response.json().catch(() => ({}));
  ui.notice = response.ok ? "" : body.error || "That didn't work.";
  if (!response.ok) render(true);
  return response.ok;
}
const waiting = () => { try { return JSON.parse(localStorage.getItem("karma-waiting") || "[]"); } catch { return []; } };
const keepWaiting = (list) => { try { localStorage.setItem("karma-waiting", JSON.stringify(list)); } catch { /* private mode */ } };

async function say(text) {
  if (!offline && (await act("say", { text }))) return;
  if (offline) { keepWaiting([...waiting(), text]); render(true); }
}
async function listen() {
  for (;;) {
    try {
      const response = await fetch(`/api/state?since=${S ? S.version : 0}`);
      if (response.status === 401) {
        thread.replaceChildren(h("div", { class: "karma" }, h("p", {}, "This device isn't paired yet. Start Karma on your laptop and open the link it prints.")));
        $("status").textContent = "Not paired";
        $("composer").hidden = true;
        return;
      }
      if (!response.ok) throw new Error();
      S = await response.json();
      const back = offline;
      offline = false;
      if (back || waiting().length) {
        const list = waiting();
        keepWaiting([]);
        for (const text of list) await act("say", { text });
      }
      render();
    } catch {
      offline = true;
      render();
      await new Promise((done) => setTimeout(done, 3000));
    }
  }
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
/** The checks of a task as rows to change, take out or add to. */
const checkRows = (texts, change, remove, add) => h("div", { class: "checks" },
  texts.map((text, i) => h("div", { class: "line" }, mark(false),
    words(`Check ${i + 1}`, text, 120, (now) => change(i, now), { placeholder: "What would prove it?" }),
    texts.length > 1 && cross(`Remove check ${i + 1}`, () => remove(i)))),
  h("button", { type: "button", class: "line add", onclick: add }, icon(ICONS.plus, 24, { "stroke-width": 1.8 }), "Add a check"));

/** A time as the day it's on here, the way a date field wants it. */
const dayOf = (at) => { const d = new Date(at * 1000); return at ? `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}` : ""; };
/** The day something is due, to set or clear. */
function dueField(value, change) {
  const field = h("input", { type: "date", "aria-label": "Due", value, oninput: () => { change(field.value); clear.hidden = !field.value; field.classList.toggle("blank", !field.value); }, onclick: () => { try { field.showPicker(); } catch { /* typing works too */ } } });
  const clear = cross("Remove the due date", (e) => { e.preventDefault(); field.value = ""; change(""); clear.hidden = true; field.classList.add("blank"); });
  clear.hidden = !value;
  field.classList.toggle("blank", !value);
  return h("label", { class: "where" }, icon(ICONS.day, 24, { "stroke-width": 1.6 }), h("span", {}, "Due"), field, clear);
}

const checkLine = (task, check) => h("div", { class: "check" }, mark(check.met),
  h("div", {}, h("b", {}, check.text), h("div", { class: "mut" }, check.proof)),
  glass(check.met ? "That's wrong" : "Mark done", () => act("flip", { task: task.id, check: check.id })));
const looking = (task) => h("div", { class: "mut" }, `Looking in: ${task.where}`);
const startEdit = (task, key) => { ui.due[key] = dayOf(task.due); ui.editing[key] = task.checks.map((c) => ({ id: c.id, text: c.text })); render(); };
const editor = (task, key, edits) => [
  checkRows(edits.map((c) => c.text), (i, now) => { edits[i].text = now; }, (i) => { edits.splice(i, 1); render(); }, () => { edits.push({ text: "" }); render(); }),
  dueField(ui.due[key], (now) => { ui.due[key] = now; }),
  h("div", { class: "row" },
    pill("Save", async () => { if (await act("edit", { task: task.id, checks: edits, ...(ui.due[key] !== dayOf(task.due) && { due: ui.due[key] }) })) { delete ui.editing[key]; render(); } }, true),
    pill("Cancel", () => { delete ui.editing[key]; render(); }))];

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
      h("span", {}, h("b", {}, task.name), h("span", { class: "mut" }, task.status)),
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
        next && task.drafts && pill("Draft it for me", () => act("draft", { task: task.id, check: next.id }), true, { disabled: S.busy }),
        next && shows(task, pill),
        pill("Edit checks", () => startEdit(task, key)),
        pill("Delete task", () => act("delete", { task: task.id }))));
  }
  row.append(body);
  return row;
}
/** A way to get to the work itself: the file, or the page on GitHub. */
const shows = (task, make, main = false) => task.link ? h("a", { class: `${make === glass ? "pill glass" : "pill"}${main ? " main" : ""}`, href: task.link, target: "_blank", rel: "noreferrer" }, "Open on GitHub")
  : task.file && S.local && (make === glass ? glass(`Open ${task.file}`, () => act("open", { task: task.id })) : pill(`Open ${task.file}`, () => act("open", { task: task.id }), main));
function removedRow() {
  return S.removed && h("div", { class: "task pad", "data-row": "removed" },
    h("div", { class: "undo" }, h("span", { class: "mut" }, `Deleted "${S.removed}"`), glass("Undo", () => act("restore"))));
}
function draftCard(m) {
  const local = (ui.lines[m.id] ??= { name: m.name, checks: [...m.checks], target: m.options[0].path, due: dayOf(m.due) });
  const ready = local.checks.some((c) => c.trim());
  const go = pill("Looks right", () => { const { due, ...rest } = local; act("confirm", { message: m.id, ...rest, ...(due !== dayOf(m.due) && { due }) }); }, true, { disabled: !ready });
  const hint = h("div", { class: "mut", hidden: ready }, "Add at least one check, so I know what to look for.");
  const watch = () => { const ok = local.checks.some((c) => c.trim()); go.disabled = !ok; hint.hidden = ok; };
  const where = h("select", { "aria-label": "Where to look", onchange: (e) => { local.target = e.target.value; } }, m.options.map((o) => h("option", { value: o.path }, o.label)));
  where.value = local.target;
  return h("div", { class: "card plan" },
    h("div", { class: "head" }, flower(54, 0), h("div", {}, words("Task", local.name, 80, (now) => { local.name = now; }), h("div", { class: "mut" }, "Tap any of this to change it"))),
    checkRows(local.checks, (i, now) => { local.checks[i] = now; watch(); }, (i) => { local.checks.splice(i, 1); render(true); }, () => { local.checks.push(""); render(true); }),
    hint,
    h("label", { class: "where" }, icon(ICONS.folder, 24, { "stroke-width": 1.6 }), h("span", {}, "Look in"), where, icon(ICONS.down, 16)),
    dueField(local.due, (now) => { local.due = now; }),
    h("div", { class: "row" }, go, pill("Not a task", () => act("drop", { message: m.id }))));
}
function suggestionCard(m, box = "card pad") {
  const item = S.suggestions[m.suggestion];
  if (!item) return null;
  const id = m.suggestion, editing = ui.editing["s" + id];
  const redraw = () => render(true);
  if (item.status === "settled") return h("div", { class: "card pad mut" }, "You no longer need this one.");
  if (item.status !== "open") {
    return h("div", { class: "card pad" }, h("div", { class: "draftline" }, item.text),
      h("div", { class: "undo" }, h("span", { class: "mut" }, item.status === "added" ? `Added to ${item.name}` : "You said it's already done"), glass("Undo", () => act("undo", { suggestion: id }))));
  }
  const text = editing ?? item.text;
  return h("div", { class: box },
    box !== "card pad" && h("b", {}, m.text),
    editing === undefined ? h("div", { class: "draftline" }, text)
      : h("textarea", { class: "field", rows: 4, "aria-label": "Text to add", value: text, oninput: (e) => { ui.editing["s" + id] = e.target.value; } }),
    item.after && h("div", { class: "mut" }, `Goes under "${item.after.replace(/^#+\s*/, "")}"`),
    h("div", { class: "row" },
      pill(`Add to ${item.name.split("/").pop()}`, async () => { if (await act("apply", { suggestion: id, text: ui.editing["s" + id] ?? item.text })) delete ui.editing["s" + id]; }, true),
      editing === undefined ? pill("Edit", () => { ui.editing["s" + id] = item.text; redraw(); }) : pill("Cancel", () => { delete ui.editing["s" + id]; redraw(); }),
      pill("Already done", () => act("told", { suggestion: id }))));
}
function sentCard() {
  if (!S.sent.length) return h("div", { class: "card pad mut" }, "Nothing has been sent yet.");
  return h("div", { class: "card" }, h("div", { class: "pad" }, S.sent.map((x) => {
    const open = ui.sent[x.id];
    return h("div", { class: "line", "data-row": `sent${x.id}` },
      h("button", { type: "button", class: "sent", "aria-expanded": String(!!open), onclick: () => { ui.sent[x.id] = !open; render(); } },
        h("span", {}, h("b", {}, x.what), h("span", { class: "mut" }, `${x.why}, ${x.model}`)), h("time", { class: "mut" }, time(x.at))),
      open && h("pre", { class: "fold" }, x.body || "The recording isn't kept."));
  })));
}
const folderRow = (f) => h("label", { class: "pick line" }, h("span", {}, f.label, f.full && h("span", { class: "mut" }, "Too many files to follow the deepest ones")),
  flip(`Look in ${f.label}`, f.on, () => act("toggle_folder", { path: f.path })));
const pickFolders = (id) => { ui.adding = id; ui.picked = ui.browse = null; render(); };
/** The folders Karma may look in, or its plugins. Shown in the thread when asked for, and in the settings. */
function placesCard(m) {
  if (m.app !== undefined) {
    const app = S.local && connecting(m);
    return app ? connectCard(m, app) : h("div", { class: "card pad" }, S.apps.map((a) => appRow(m, a)));
  }
  if (ui.adding === m.id) return folderCard();
  return h("div", { class: "card pad" }, S.folders.map(folderRow), S.local && h("div", { class: "row" }, pill("Add a folder", () => pickFolders(m.id))));
}
const placesFrom = (m) => m.app !== undefined ? [S.apps, connecting(m)?.id, ui.signing] : [S.folders, ui.adding === m.id && [ui.browse?.path, [...(ui.picked?.keys() ?? [])]]];
async function quit() { if ((await act("quit")) || offline) window.close(); }

const dueRow = (d) => h("div", { class: "line app", "data-row": `due${d.item}` },
  h("span", {}, h("b", {}, d.name), h("span", { class: "mut" }, [d.where, d.when && `${d.late ? "was due" : "due"} ${d.when}`].filter(Boolean).join(", "))),
  d.added ? h("span", { class: "mut" }, "On your list") : glass("Add", () => act("track", { item: d.item })));
function dueCard() {
  if (!S.due.length) return h("div", { class: "card pad mut" }, "Nothing is waiting any more.");
  return h("div", { class: "card pad" }, S.due.map(dueRow));
}

/** A loose end from the user's own notes or email. */
const looseRow = (n) => h("div", { class: "line app", "data-row": `loose${n.id}` },
  h("span", {}, h("b", {}, n.text), h("span", { class: "mut" }, [n.where, n.when && `${n.late ? "was due" : "due"} ${n.when}`].filter(Boolean).join(", "))),
  glass("Add", () => act("take", { noticed: n.id }), { "aria-label": `Add ${n.text}`, disabled: S.busy }), cross(`Don't show "${n.text}" again`, () => act("hush", { noticed: n.id })));
const looseCard = () => h("div", { class: "card pad" }, S.noticed.length ? S.noticed.map(looseRow) : h("div", { class: "mut" }, "Nothing is left open here."));

const DID = { tick: (x) => `Ticked "${x}"`, finished: (x) => `Finished "${x}"`, ask: (x) => `Asked about "${x}"`, draft: (x) => `Wrote a draft for "${x}"`, added: (x) => `Added a draft to ${x}`, watch: (x) => `Started watching for "${x}"` };
const did = (e) => (DID[e.kind] ?? String)(e.text);
function dayName(at) {
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(at * 1000).setHours(0, 0, 0, 0)) / 86400000);
  return ["Today", "Yesterday"][days] ?? new Date(at * 1000).toLocaleDateString([], { weekday: "long", day: "numeric", month: "long" });
}
function logCard() {
  const days = Map.groupBy ? Map.groupBy([...S.log].reverse(), (e) => dayName(e.at)) : new Map([["Lately", [...S.log].reverse()]]);
  return h("div", { class: "card pad" }, h("div", { class: "scroll" }, [...days].map(([name, all]) => h("div", { class: "days" }, h("b", {}, name),
    all.map((e) => h("div", { class: "did" }, h("span", {}, did(e)), h("time", { class: "mut" }, time(e.at))))))));
}
/** The one thing to start with, why, and a way straight into it. */
function firstRow(task) {
  const { check, draft } = S.first, opens = shows(task, pill, true);
  return h("div", { class: "row" }, opens,
    draft && pill("Draft what's missing", () => act("draft", { task: task.id, check }), !opens, { disabled: S.busy }),
    pill("Not today", () => act("later", { task: task.id })));
}
const looseShown = () => S.messages.some((m) => m.kind === "noticed");
function briefCard() {
  const task = S.first && S.tasks.find((t) => t.id === S.first.task), wide = roomy.matches, waits = S.due.filter((d) => !d.added);
  return h("div", { class: "stack" },
    task && h("div", { class: "card alert" }, flower(44, task.met / task.checks.length), h("div", {}, h("h2", {}, `Start with "${task.name}"`), h("div", { class: "mut" }, S.first.why), firstRow(task))),
    !wide && waits.length > 0 && h("div", { class: "card pad" }, waits.slice(0, 3).map(dueRow)),
    !wide && S.noticed.length > 0 && !looseShown() && looseCard());
}

/* ---------- plugins ---------- */

const LOGOS = {
  gmail: "M24 5.457v13.909c0 .904-.732 1.636-1.636 1.636h-3.819V11.73L12 16.64l-6.545-4.910v9.273H1.636A1.636 1.636 0 0 1 0 19.366V5.457c0-2.023 2.309-3.178 3.927-1.964L5.455 4.640 12 9.548l6.545-4.910 1.528-1.145C21.690 2.280 24 3.434 24 5.457z",
  github: "M12 .297c-6.630 0-12 5.373-12 12 0 5.303 3.438 9.800 8.205 11.385.6.113.82-.258.82-.577 0-.285-.010-1.040-.015-2.040-3.338.724-4.042-1.610-4.042-1.610C4.422 18.070 3.633 17.700 3.633 17.700c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.070 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.760-1.605-2.665-.300-5.466-1.332-5.466-5.930 0-1.310.465-2.380 1.235-3.220-.135-.303-.540-1.523.105-3.176 0 0 1.005-.322 3.300 1.230.960-.267 1.980-.399 3-.405 1.020.006 2.040.138 3 .405 2.280-1.552 3.285-1.230 3.285-1.230.645 1.653.240 2.873.120 3.176.765.840 1.230 1.910 1.230 3.220 0 4.610-2.805 5.625-5.475 5.920.420.360.810 1.096.810 2.220 0 1.606-.015 2.896-.015 3.286 0 .315.210.690.825.570C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12",
  moodle: "M12 4L0 9.200l12 5.200 9-3.900v6.200h2V9.200zM5 13.200v4.300c0 1.500 3.100 2.900 7 2.900s7-1.400 7-2.900v-4.300l-7 3.100z",
};
const logo = (app) => h("div", { class: "logo" }, LOGOS[app.id]
  ? h("svg", { width: 20, height: 20, viewBox: "0 0 24 24", fill: "currentColor", "aria-hidden": "true" }, h("path", { d: LOGOS[app.id] }))
  : h("b", { "aria-hidden": "true" }, app.name[0]));

const SEES = { gmail: "Email you send", github: "Pull requests, issues, reviews and pushes", moodle: "Assignments and quizzes" };
const TOKEN = "https://github.com/settings/personal-access-tokens/new?name=Karma&description=Lets+Karma+see+what+you+finished.+Read-only.&contents=read&issues=read&pull_requests=read&statuses=read&actions=read&expires_in=90";
const connecting = (m) => { const app = S.apps.find((a) => a.id === (ui.connect[m.id] ?? m.app)); return app && (!app.connected || app.refused) ? app : null; };
const openApp = (m, id) => { ui.connect[m.id] = id; ui.given = {}; ui.notice = ""; render(); };
function appRow(m, a) {
  const again = a.refused && S.local && glass("Connect again", () => openApp(m, a.id));
  if (!a.connected) return h("div", { class: "line app" }, logo(a), h("span", {}, h("b", {}, a.name), h("span", { class: "mut" }, SEES[a.id] ?? a.sees.replace(/ they | their /g, (w) => w === " they " ? " you " : " your ").replace(/^./, (c) => c.toUpperCase()))), S.local && glass("Connect", () => openApp(m, a.id), { "aria-label": `Connect ${a.name}` }));
  return h("div", { class: "line app" }, logo(a), h("span", {}, h("b", {}, a.name), h("span", { class: a.trouble ? "mut late" : "mut" }, a.trouble || a.who)),
    again || (S.local && glass("Disconnect", () => act("disconnect", { app: a.id }), { "aria-label": `Disconnect ${a.name}` })),
    h("label", { class: "tick" }, flip(`Look in ${a.name}`, a.on, () => act("toggle_app", { app: a.id }))));
}
function connectCard(m, app) {
  const field = (name, label, extra = {}) => h("input", { class: "field", "aria-label": label, placeholder: label, autocomplete: "off", autocapitalize: "none", spellcheck: "false", value: ui.given[name] ?? "", oninput: (e) => { ui.given[name] = e.target.value; }, ...extra });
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
    h("div", {}, steps), link && out(...link),
    ...fields.map((f) => field(f.name, f.label, f.secret ? secret : {})), note && small(note),
  ];
  const parts = app.form ? described(app.form) : {
    gmail: () => [
      h("div", {}, "Make an app password for Karma in your Google Account, then paste it here. Your account needs 2-Step Verification for this."),
      out("Open Google's app passwords", "https://myaccount.google.com/apppasswords"),
      field("address", "Gmail address", { type: "email" }), field("password", "App password, 16 letters", secret),
      small("Karma opens only your Sent folder, and only to read. The app password itself could do more, so it stays on this laptop, and you can remove it in your Google Account at any time."),
    ],
    github: () => [
      app.gh && h("div", { class: "stack" }, h("div", {}, "This laptop has GitHub's gh command. If you're signed in there, Karma can use that. It could do more than read, but Karma only reads."), h("div", { class: "row" }, pill("Use my gh sign-in", () => connect({ gh: true }), true, { disabled: ui.signing }))),
      h("div", {}, app.gh ? "Or make a token that can only read, and paste it here." : "Make a token that can only read, and paste it here."),
      out("Make a read-only token on GitHub", TOKEN),
      small('Under "Repository access", pick the repositories you work in.'),
      field("token", "GitHub token", secret), small("It's saved only on this laptop."),
    ],
    moodle: () => [
      h("div", {}, "Sign in the way you do in Moodle's own app."),
      field("site", "Moodle address, such as moodle.college.edu", { type: "url", inputmode: "url" }), field("user", "Username"), field("password", "Password", secret),
      small("Karma swaps your password for a key and doesn't keep it. If your college signs you in through Google or a page of its own, this won't work."),
    ],
  }[app.id]();
  return h("form", { class: "card pad", novalidate: true, onsubmit: (e) => { e.preventDefault(); if (!ui.signing) connect({ ...ui.given }); } },
    h("h2", {}, `Connect ${app.name}`), parts, m === PLUGINS && trouble(),
    h("div", { class: "row" }, h("button", { type: "submit", class: app.gh ? "pill" : "pill main", disabled: ui.signing }, ui.signing ? "Connecting" : "Connect"), pill("Cancel", () => openApp(m, ""), false, { disabled: ui.signing })));
}

/* ---------- key and folders ---------- */

async function browse(path) {
  const response = await fetch("/api/folders" + (path ? `?path=${encodeURIComponent(path)}` : ""));
  ui.browse = await response.json();
  render(true);
}
function keyCard() {
  const input = h("input", { class: "field", type: "password", "aria-label": "Sarvam API key", placeholder: "Sarvam API key", autocomplete: "off" });
  return h("form", { class: "card pad", onsubmit: async (e) => { e.preventDefault(); if (await act("key", { key: input.value })) input.value = ""; } },
    input, h("div", { class: "mut" }, "It's saved only on this laptop."), h("div", { class: "row" }, h("button", { type: "submit", class: "pill main" }, "Save key")));
}
/** `bare` leaves the buttons to whoever shows it. */
function folderCard(bare = false) {
  ui.picked ??= new Map(S.folders.map((f) => [f.path, f.label]));
  if (!ui.browse) { browse(); return h("div", { class: "card pad mut" }, "Looking for your folders"); }
  const b = ui.browse, n = ui.picked.size;
  const flip = (f) => { ui.picked.has(f.path) ? ui.picked.delete(f.path) : ui.picked.set(f.path, `${b.label}/${f.name}`); render(true); };
  return h("div", { class: "card pad" },
    h("div", { class: "edit" }, h("h2", {}, b.home ? "Your home folder" : b.label), !b.home && link("Back", () => browse(b.up))),
    h("div", { class: "scroll" }, b.folders.length ? b.folders.map((f) => h("div", { class: "folder line" },
      h("label", { class: "pick" }, h("input", { type: "checkbox", checked: ui.picked.has(f.path), onchange: () => flip(f) }), h("span", {}, f.name)),
      h("button", { type: "button", class: "icon", "aria-label": `Open ${f.name}`, onclick: () => browse(f.path) }, icon(ICONS.right, 18))))
      : h("div", { class: "mut" }, "No folders in here.")),
    n > 0 && h("div", { class: "mut" }, `Picked: ${[...ui.picked.values()].join(", ")}`),
    !bare && h("div", { class: "row" }, pill(n ? `Watch ${n === 1 ? "this folder" : `these ${n} folders`}` : "Pick at least one", async () => {
      if (!(await act("folders", { paths: [...ui.picked.keys()] }))) return;
      ui.adding = ui.picked = ui.browse = null;
      render();
    }, true, { disabled: !n }), pill("Cancel", () => { ui.adding = ui.picked = ui.browse = null; render(); })));
}
const keyAsk = (text) => talk(S.rejected ? "Paste another API key to keep going." : text, keyCard());

/* ---------- the thread ---------- */

const talk = (text, card, error) => h("div", { class: `karma stack${error ? " error" : ""}` }, text && h("p", {}, text), card);
/** Why the microphone didn't start, and which button to press again once that's sorted out. */
export const micTrouble = (error, again) => error.name === "NotFoundError"
  ? { text: "I can't find a microphone", hint: "Plug one in or switch it on, then try again. You can always type instead.", again }
  : { text: "I can't use the microphone yet", hint: "Allow it for Karma in your browser's site settings, then try again. You can always type instead.", again };
const micCard = ({ text, hint, again }) => h("div", { class: "card alert" },
  h("span", { class: "badge" }, icon(ICONS.mute, 22, { "stroke-width": 1.8 })),
  h("div", {}, h("h2", {}, text), h("div", { class: "mut" }, hint), pill("Try again", () => { notice(""); $(again).click(); })),
  cross("Dismiss", () => notice("")));
const tries = (...texts) => h("div", { class: "row" }, texts.map((x) => pill(x, () => say(x))));
const HELP = () => [
  ["I tell you what matters", "Each morning, and before something is due. I also look for things you left open in your notes."],
  ["I tick it off, with proof", "A file you saved or a commit has to show it's done. If I'm not sure, I ask."],
  ["I can draft what's missing", "Once part of a task is done. It goes in your file only when you tap Add, or clearly say yes out loud."],
  canRecord && ["You can just talk", "Tap the wave beside the mic, and cut in whenever you like."],
  ["I only look where you let me", "In the folders you pick, and in the apps you connect. For anything else, open the task and tap Mark done."],
].filter(Boolean);
const reasons = (m) => m.advice && h("div", { class: "mut" }, `${m.advice} ${m.seen ? `I saw ${m.seen}` : ""}`);
const answers = (m) => h("div", { class: "row" }, pill("Yes, it's done", () => act("answer", { message: m.id, yes: true }), m.lean !== ""), pill("Not yet", () => act("answer", { message: m.id, yes: false })));
export function build(m) {
  if (m.role === "user") return h("div", { class: "me" }, h("span", {}, m.text));
  const task = m.task && S.tasks.find((t) => t.id === m.task);
  switch (m.kind) {
    case "draft": return talk(m.text, draftCard(m));
    case "list": return talk(m.text, h("div", { class: "card" }, S.tasks.map((t) => taskRow(t, `${m.id}:${t.id}`)), removedRow()));
    case "task": return talk(m.text, task ? h("div", { class: "card" }, taskRow(task, m.id, m.open)) : S.removed && h("div", { class: "card" }, removedRow()));
    case "finished": return talk(m.text, h("div", { class: "stack" }, fullBloom(task), task && h("div", { class: "card" }, taskRow(task, m.id))));
    case "suggestion": return talk(m.text, suggestionCard(m));
    case "ask": return talk(m.text, m.answer ? h("div", { class: "mut" }, m.answer) : task && h("div", { class: "stack" }, reasons(m), answers(m)));
    case "brief": return talk(m.text, briefCard());
    case "noticed": return talk(m.text, roomy.matches ? S.noticed.length > 0 && h("div", { class: "mut" }, "They're on the left.") : looseCard());
    case "log": return talk(m.text, logCard());
    case "sent": return talk(m.text, sentCard());
    case "places": return talk(m.text, placesCard(m));
    case "due": return talk(m.text, dueCard());
    case "examples": return talk(m.text, !roomy.matches && tries("Update my resume", "Finish my README")); // the board has some too
    case "help": return talk(m.text, h("div", { class: "stack" },
      h("div", { class: "card pad" }, HELP().map(([what, more]) => h("div", {}, h("b", {}, what), h("div", { class: "mut" }, more)))),
      S.started && tries("What's new?", "What's on my list?", S.due.length ? "What's due?" : "Connect an app")));
    default: return talk(m.text, null, m.error);
  }
}
export function depends(m) {
  // Whatever this message draws from. It is redrawn only when this changes, so typing is never interrupted.
  const own = Object.entries(ui.open).filter(([k]) => k.startsWith(m.id));
  const edits = Object.entries(ui.editing).filter(([k]) => k.startsWith(m.id)).map(([k, v]) => [k, v.length]);
  if (m.kind === "draft") return [m, ui.lines[m.id]?.checks.length];
  if (m.kind === "list") return [m, S.tasks, S.removed, S.busy, own, edits];
  if (["task", "finished", "ask"].includes(m.kind)) return [m, S.tasks.find((t) => t.id === m.task), S.removed, S.busy, own, edits];
  if (m.kind === "suggestion") return [m, S.suggestions[m.suggestion], ui.editing["s" + m.suggestion] === undefined];
  if (m.kind === "help") return [m, S.started, !!S.due.length];
  if (m.kind === "due") return [m, S.due];
  if (m.kind === "brief") return [m, S.first, S.first && S.tasks.find((t) => t.id === S.first.task), S.busy, roomy.matches || [S.due, S.noticed, looseShown()]];
  if (m.kind === "noticed") return [m, S.noticed, S.busy, roomy.matches];
  if (m.kind === "examples") return [m, roomy.matches];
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
  return h("div", { class: "petals", role: "img", "aria-label": `Step ${step + 1} of 6: ${STEPS[step]}` }, svg,
    STEPS.map((name, k) => {
      const label = h("span", { class: k === step ? "now" : k < step ? "done" : "" }, name), turn = k * Math.PI / 3;
      Object.assign(label.style, { left: `${50 + 66 * Math.sin(turn)}%`, top: `${50 - 60 * Math.cos(turn)}%` });
      return label;
    }));
}
/** What Karma does, shown once: they say it, they do it, it gets ticked. */
const sample = () => h("div", { class: "sample" },
  h("div", {}, h("b", {}, "You say it"), h("div", { class: "me" }, h("span", {}, "Update my resume with my new job"))),
  h("div", {}, h("b", {}, "You do it"), h("div", { class: "page-bit" }, h("div", { class: "mut" }, "resume.md"), h("div", {}, "Experience"), h("div", { class: "fresh" }, "Engineer, Acme"), h("div", {}, "Intern, Beta"))),
  h("div", {}, h("b", {}, "I tick it off"), h("div", { class: "check" }, mark(true), h("div", {}, h("b", {}, "Shows the new job"), h("div", { class: "mut" }, '1 new line in resume.md: "Engineer, Acme"')))));
const FIRST = [
  () => ({ title: "The to-do list you never have to update", about: "Tell me what you need to do, then just do it. I look at the work itself and tick it off, with proof.",
    show: sample(), next: "Set me up", then: () => go(1) }),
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
    const field = h("input", { class: "field", type: "password", "aria-label": "Sarvam API key", placeholder: S.key ? "Paste another key to use that instead" : "Paste your Sarvam API key", autocomplete: "off", spellcheck: "false", value: ui.given.key ?? "",
      oninput: () => { ui.given.key = field.value; const next = $("next"); if (next) next.disabled = !typed() && !S.key; }, onkeydown: (e) => { if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); save(); } } });
    return { title: S.key ? "Your key is in place" : "Give me a key to think with", about: "I use Sarvam's models to understand your tasks and judge your work. They run on your own Sarvam account and its credits.",
      show: h("div", { class: "stack" }, !S.key && out("Get a key from Sarvam", "https://indus.sarvam.ai/"), field, h("div", { class: "mut" }, "It's saved only on this laptop.")),
      next: ui.saving ? "Checking the key" : "Continue", ready: !ui.saving && (S.key || typed()), then: save };
  },
  () => ({ title: "Where may I look?", about: "Pick the folders you work in. I see nothing outside them. While I watch a task, I send Sarvam the text of files that change there. I skip files that look like secrets, and blank out keys I recognise.",
    show: folderCard(true),
    next: "Continue", ready: ui.picked?.size > 0, then: async () => { if (await act("folders", { paths: [...ui.picked.keys()] })) { ui.picked = ui.browse = null; go(3); } } }),
  () => {
    const form = connecting(PLUGINS), some = S.apps.some((a) => a.connected);
    return { title: "Do you finish things in apps too?", about: !form && "Connect the ones you use, and I can tick off what you do there. I only ever read from them.",
      show: placesCard(PLUGINS), next: !form && (some ? "Continue" : "Skip for now"), then: () => go(4) };
  },
  () => ({ title: "When should I speak up?", about: "I send no reminders between 10 at night and 8 in the morning. You can change all of this later in Settings.", show: PAGES.general.draw(), next: "Start watching", then: () => act("begin") }),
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
  pane("step", [step, S.key, S.apps, S.brief, S.notify, S.login, S.icon, offline, ui.notice, ui.saving, step === 3 && placesFrom(PLUGINS), step === 2 && [ui.browse?.path, [...(ui.picked?.keys() ?? [])]]], () => {
    const { title, about, show, next, ready = true, then } = FIRST[step]();
    return h("div", { class: "step page" }, h("div", { class: "step-body" }, h("h2", { tabindex: -1 }, title), about && h("p", { class: "mut" }, about), show, !(step === 3 && !next) && trouble()),
      next && h("div", { class: "step-foot" }, step > 0 && pill("Back", () => go(step - 1)), h("span", {}), pill(next, then, true, { id: "next", disabled: !ready })));
  });
  if (moved && stepFrom < 6) $("step").querySelector("h2").focus({ preventScroll: true });
}
/** Set up: the flower carries on over to the board, where its last petal waits. */
function land() {
  stepDrawn = -1;
  try { localStorage.removeItem("karma-step"); } catch { /* private mode */ }
  const change = () => { ready = false; render(); ($("board").querySelector(".first .field") ?? $("message")).focus(); };
  if (still.matches || document.hidden || !document.startViewTransition) return change();
  document.startViewTransition(change).ready.catch(() => {});
}
const elsewhere = () => [["w1", talk("Hi, I'm Karma, the to-do list you never have to update.")], ["w2", talk("Finish setting me up on your laptop, then come back here.")]];

let bloomed; // when the last petal opened, with their first task
/** What to do next, for someone new, until Karma has ticked something off for them. */
function guide() {
  const done = () => act("guide"), task = S.tasks[0];
  bloomed ??= S.guide === "work" && panes.board ? performance.now() : -Infinity;
  const whole = () => flower(44, 1, 5, performance.now() - bloomed);
  if (S.guide === "work" && task) return h("div", { class: "card guide" }, whole(), h("div", {}, h("b", {}, "Now just do it"),
    h("div", { class: "mut" }, task.drafts ? `${task.file ? `Open ${task.file}` : "Open a file for it"}, make a start and save. A few seconds after you stop, I look at it and tick what's done.`
      : `Do it in ${task.where}, the way you always do. I look there every few minutes and tick what's done.`)), cross("Hide this", done));
  if (S.guide === "tick") return h("div", { class: "card guide" }, whole(), h("div", {}, h("b", {}, "That was your first tick"),
    h("div", { class: "mut" }, `You did the work and never touched the list. That's all there is to it.${S.brief ? ` Your first brief comes tomorrow at ${clock(S.brief)}.` : ""}`),
    h("div", { class: "row" }, pill("Add another task", () => { done(); $("message").focus(); }),
      S.local && !S.apps.some((a) => a.connected) && pill("Connect a plugin", () => { done(); openPanel("plugins"); }),
      canRecord && pill("Talk with me", () => { done(); $("talk").click(); }))), cross("Hide this", done));
  return null;
}

/* ---------- on a computer: the list and the places beside the thread ---------- */

const roomy = matchMedia("(min-width: 900px) and (min-height: 480px)"), roomier = matchMedia("(min-width: 1140px)"); // a phone on its side is wide too, but not tall
let undone, fresh; // a deletion that's no news here any more, and one that still is

function plot(task) {
  const key = `board:${task.id}`, edits = ui.editing[key], next = task.checks.find((c) => !c.met), { from, age } = growth(task), first = S.first?.task === task.id && !edits;
  return h("article", { class: first ? "plot first" : "plot", "data-row": key }, flower(92, task.met / task.checks.length, from, age),
    h("div", { class: "about" }, first && S.tasks.filter(isOpenTask).length > 1 && h("div", { class: "tag" }, "Start here"),
      h("h3", {}, task.name), h("div", { class: task.late ? "mut late" : "mut" }, task.status),
      edits ? editor(task, key, edits) : [
        ...task.checks.map((check) => checkLine(task, check)),
        first && h("div", { class: "start" }, firstRow(task)),
        h("div", { class: "foot" }, looking(task), h("div", { class: "row" },
          !first && next && shows(task, glass),
          !(first && S.first.draft) && next && task.drafts && glass("Draft it for me", () => act("draft", { task: task.id, check: next.id }), { disabled: S.busy }),
          glass("Edit", () => startEdit(task, key), { "aria-label": `Edit ${task.name}` }),
          glass("Delete", () => act("delete", { task: task.id }), { "aria-label": `Delete ${task.name}` })))]));
}
const isOpenTask = (t) => t.met < t.checks.length;
/** Something that waits for an answer: a question, or a draft to look at. */
function need(m) {
  if (m.kind === "suggestion") return h("div", { "data-row": `need${m.id}` }, suggestionCard(m, "need"));
  const task = S.tasks.find((t) => t.id === m.task), check = task?.checks.find((c) => c.id === m.check);
  return h("div", { class: "need", "data-row": `need${m.id}` }, h("b", {}, `Is "${check?.text}" done?`), h("div", { class: "mut" }, `For "${task?.name}". `, m.advice), m.seen && h("div", { class: "seen" }, `I saw ${m.seen}`), answers(m));
}
const many = (n, one, more) => n === 1 ? `One ${one}` : `${n} ${more}`;
/** What Karma is doing this moment, or the last thing it did. */
function nowLine() {
  const last = S.log.at(-1);
  return S.doing ? `${S.doing}` : S.paused ? "Paused. I'm not looking at anything." : last ? `${did(last)}, ${dayName(last.at) === "Today" ? "" : `${dayName(last.at).toLowerCase()} `}${time(last.at)}` : "I'm watching. You'll see here what I do.";
}
function board() {
  const all = S.tasks.filter(isOpenTask), done = S.tasks.filter((t) => !isOpenTask(t)).reverse();
  const place = (t) => [S.first?.task === t.id ? 0 : 1, t.due || Infinity];
  const open = all.map((t) => [place(t), t]).sort(([a], [b]) => a[0] - b[0] || (a[1] === b[1] ? 0 : a[1] - b[1])).map(([, t]) => t);
  const waits = S.due.filter((d) => !d.added), few = ui.allDone ? done : done.slice(0, 6), needs = S.needs;
  const empty = !open.length && !needs.length, bare = empty && !done.length && !waits.length && !S.noticed.length && !(S.removed && S.removed !== undone);
  const fresh = empty && !done.length && ["task", "plan"].includes(S.guide) && S.guide; // their very first task, the last petal
  const add = () => { const text = ui.first.trim(); if (text && !S.busy) { ui.first = ""; say(text); } };
  const field = fresh === "task" && h("input", { class: "field", type: "text", "aria-label": "Your first task", placeholder: "Such as: finish my lab report by Friday", maxlength: 600, autocomplete: "off", value: ui.first, disabled: S.busy, oninput: () => { ui.first = field.value; } });
  if (fresh) return h("div", { class: bare ? "sheet bare" : "sheet" }, h("div", { class: "idle" }, flower(150, 5 / 6)),
    h("h2", {}, fresh === "plan" ? "Does this look right?" : S.busy ? "One moment" : "What do you want to get done first?"),
    h("p", { class: "mut" }, fresh === "plan" ? "On the right is what I'll look for. Change anything that's off, then press Looks right." : S.busy ? "I'm working out how to tell when it's done."
      : "Pick something real that you can start today. I'll work out how to tell when it's done."),
    field && h("form", { class: "first", onsubmit: (e) => { e.preventDefault(); add(); } }, field, h("button", { type: "submit", class: "pill main", disabled: S.busy }, "Add it")),
    field && !S.busy && tries("Update my resume", "Finish my report by Friday"),
    S.noticed.length > 0 && !S.busy && field && h("div", { class: "part" }, h("h3", { class: "soft" }, "Or start with something still open in your notes"), S.noticed.map(looseRow)));
  return h("div", { class: bare ? "sheet bare" : "sheet" },
    empty && h("div", { class: "idle" }, flower(150, done.length ? 1 : 0)),
    h("h2", {}, needs.length ? many(needs.length, "thing needs you", "things need you") : open.length ? many(open.length, "thing to do", "things to do") : done.length ? "All done" : "What do you want to get done?"),
    empty ? h("p", { class: "mut" }, "Tell me, then just do it. I look at the work itself, and tick it off when I see the proof.")
      : h("p", { class: "mut now" }, h("i", {}), h("span", { id: "now" }, nowLine())),
    (!needs.length || S.guide === "tick") && guide(),
    empty && tries("Update my resume", "Finish my report by Friday", "What can you do?"),
    needs.length > 0 && h("div", { class: "needs" }, needs.map(need)),
    needs.length > 0 && open.length > 0 && h("h3", { class: "soft gap" }, many(open.length, "thing to do", "things to do")),
    open.map(plot),
    S.removed && S.removed !== undone && removedRow(),
    !empty && h("button", { type: "button", class: "line add", onclick: () => $("message").focus() }, icon(ICONS.plus, 22, { "stroke-width": 1.8 }), "Add a task"),
    S.noticed.length > 0 && h("div", { class: "part" }, h("h3", { class: "soft" }, "Still open in your notes and email"), S.noticed.map(looseRow)),
    waits.length > 0 && h("div", { class: "part" }, h("h3", { class: "soft" }, "Waiting in your apps"), waits.map(dueRow)),
    done.length > 0 && h("div", { class: "part finished" }, h("h3", { class: "soft" }, "Finished"), few.map((t) => taskRow(t, `board:${t.id}`)),
      few.length < done.length && link(`Show all ${done.length}`, () => { ui.allDone = true; render(); })));
}
const lately = () => S.log.filter((e) => e.kind !== "watch").slice(-3).reverse(); // they know what they added themselves
function side() {
  const on = S.apps.filter((a) => a.connected), wrong = on.find((a) => a.trouble);
  return h("div", { class: "places" }, h("h2", { class: "soft" }, "Where I look"),
    S.folders.map((f) => h("label", { class: "pick" }, icon(ICONS.folder, 20, { "stroke-width": 1.7 }), h("span", {}, f.label, f.full && h("span", { class: "mut" }, "Too many files to follow the deepest ones")),
      flip(`Look in ${f.label}`, f.on, () => act("toggle_folder", { path: f.path })))),
    S.local && h("button", { type: "button", class: "pick add", onclick: () => { openPanel("folders"); pickFolders(FOLDERS.id); } }, icon(ICONS.plus, 20, { "stroke-width": 1.7 }), "Add a folder"),
    h("button", { type: "button", class: "pick", onclick: () => openPanel("plugins") }, icon(ICONS.plug, 20, { "stroke-width": 1.7 }),
      h("span", {}, "Plugins", h("span", { class: wrong ? "mut late" : "mut" }, wrong ? wrong.trouble : on.map((a) => a.on ? a.name : `${a.name} (off)`).join(", ") || "None connected yet")), icon(ICONS.right, 16)),
    lately().length > 0 && h("div", { class: "lately" }, h("header", {}, h("h2", { class: "soft" }, "Lately"), link("See more", () => say("What have you done lately?"))), lately().map((e) => h("div", {}, did(e), h("time", { class: "mut" }, dayName(e.at) === "Today" ? time(e.at) : dayName(e.at))))));
}
/** When Karma gives its daily brief. A time that was said in the conversation joins the choices. */
const clock = (at) => new Date(2026, 0, 1, ...at.split(":")).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
function briefPick() {
  const times = [...new Set(["06:00", "07:00", "08:00", "09:00", "10:00", "11:00", "18:00", "21:00", S.brief].filter(Boolean))].sort();
  const pick = h("select", { "aria-label": "Daily brief", onchange: () => act("brief", { at: pick.value }) }, h("option", { value: "" }, "Off"), times.map((at) => h("option", { value: at }, clock(at))));
  pick.value = S.brief;
  return setting("Daily brief", "What's due, what needs you, and where to start", pick);
}
const panes = {};
function pane(id, sources, make) {
  const sig = JSON.stringify(sources), now = panes[id];
  if (now?.sig === sig) return;
  const node = make(), at = now?.node.contains(document.activeElement) && document.activeElement;
  // These redraw as a whole, so whoever is typing or using the keyboard in one keeps their place
  const row = at && at.closest("[data-row]")?.dataset.row, inRow = (all) => [...((row && all.querySelector(`[data-row="${row}"]`)) || all).querySelectorAll("button, input, textarea")];
  const was = at && inRow(now.node), select = at && [at.selectionStart, at.selectionEnd]; // both null where there is no text
  if (now) replace(now.node, node); else $(id).replaceChildren(node);
  panes[id] = { sig, node };
  const same = at && inRow(node), next = same && same.length === was.length && same[was.indexOf(at)];
  if (next && next.tagName === at.tagName) {
    next.focus({ preventScroll: true });
    if (at.matches("textarea, input[type=text]")) next.setSelectionRange(...select);
  }
}
function spread() {
  const wide = roomy.matches && S.started, own = (list) => Object.entries(list).filter(([k]) => k.startsWith("board:"));
  $("app").classList.toggle("wide", wide);
  $("app").classList.toggle("setting", settingUp());
  $("setup").hidden = !settingUp();
  $("composer").hidden = !S.started;
  if (settingUp()) drawSetup();
  if (!wide) return;
  undone ??= S.removed;
  if (!S.removed) undone = fresh = "";
  else if (S.removed !== undone && S.removed !== fresh) {
    const name = fresh = S.removed;
    setTimeout(() => { if (fresh === name) { undone = name; render(); } }, 30000);
  }
  pane("board", [S.tasks, S.removed !== undone && S.removed, S.busy, S.due, S.first, S.noticed, S.guide, S.guide === "tick" && S.brief, S.needs.map((m) => [m, S.suggestions[m.suggestion], ui.editing["s" + m.suggestion] === undefined]), ui.allDone, own(ui.open), own(ui.editing).map(([k, v]) => [k, v.length])], board);
  if ($("now")) relabel($("now"), nowLine());
  $("board").classList.toggle("busy", !!S.doing);
  if (roomier.matches) pane("side", [S.folders, S.apps, S.local, lately()], side);
}
for (const size of [roomy, roomier]) size.addEventListener("change", () => render(true));

/* ---------- the menu and the settings ---------- */

const menu = $("menu"), panel = $("panel");
menu.addEventListener("beforetoggle", (e) => {
  if (e.newState !== "open") return;
  const item = (text, d, onclick) => h("button", { type: "button", onclick: () => { menu.hidePopover(); onclick(); } }, icon(d, 20, { "stroke-width": 1.7 }), text);
  menu.replaceChildren(...[
    ...(S?.started ? [item("Settings", ICONS.sliders, () => openPanel("general")), item("Plugins", ICONS.plug, () => openPanel("plugins")), item("What have you sent?", ICONS.plane, () => say("What have you sent?"))] : []),
    isDark() ? item("Light theme", ICONS.sun, swapTheme) : item("Dark theme", ICONS.moon, swapTheme),
    S?.local && item("Quit Karma", ICONS.power, quit)].filter(Boolean));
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
  general: { name: "General", from: () => [S.brief, S.notify, S.login, S.icon], draw: () => h("div", { class: "card pad" },
    briefPick(),
    S.local && S.notify.able && setting("Desktop notifications", "When I tick something off, need an answer or have a reminder", flip("Desktop notifications", S.notify.on, () => act("notify"))),
    S.local && setting("Start when I log in", "I start watching on my own, without opening a window", flip("Start when I log in", S.login, () => act("login"))),
    S.local && h("div", { class: "pick line" }, h("span", {}, h("b", {}, "Karma's icon in your apps"), h("span", { class: "mut" }, "Opens me like any other app, without a terminal")), S.icon ? h("span", { class: "mut have" }, "Added") : glass("Add", () => act("icon"), { "aria-label": "Add Karma's icon to your apps" }))) },
  folders: { name: "Folders", about: "I see nothing outside these folders.", from: () => placesFrom(FOLDERS), draw: () => placesCard(FOLDERS) },
  plugins: { name: "Plugins", about: "Connect the apps you work in, and I can tick off what you finish there. I only ever read from them.", from: () => placesFrom(PLUGINS), draw: () => placesCard(PLUGINS) },
};
const trouble = () => (offline || ui.notice) && h("p", { class: "late", role: "alert" }, offline ? "I can't reach Karma. Open it again, then try once more." : ui.notice);
const tidyPanel = () => { ui.notice = ""; ui.given = {}; ui.connect[PLUGINS.id] = ""; if (ui.adding === FOLDERS.id) ui.adding = null; };
function openPanel(page) {
  tidyPanel();
  ui.page = page;
  delete panes["panel-body"]; // a new page just appears, only changes on the same one glide
  panel.replaceChildren(
    h("nav", { "aria-label": "Settings" }, h("h2", { id: "panel-title" }, "Settings"),
      h("div", {}, Object.entries(PAGES).map(([id, { name }]) => h("button", { type: "button", "aria-current": id === page && "page", autofocus: id === page, onclick: () => { openPanel(id); panel.querySelector("[aria-current]").focus(); } }, name)))),
    h("div", { id: "panel-body", class: "page", tabindex: -1 }),
    cross("Close settings", () => panel.close()));
  if (!panel.open) panel.showModal();
  render();
}
function drawPanel() {
  if (!panel.open) return;
  const { name, about, from, draw } = PAGES[ui.page], form = ui.page === "plugins" && connecting(PLUGINS);
  pane("panel-body", [from(), S.local, offline, ui.notice], () => h("div", {}, h("h3", {}, name), about && !form && h("p", { class: "mut" }, about), draw(), !form && trouble()));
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

const drawn = new Map();
function render(force = false) {
  if (!S) { if (offline) $("status").textContent = "Can't reach Karma"; return; }
  if (stepDrawn >= 0 && S.started) return land();
  spread();
  drawPanel();
  const rows = [];
  if (!S.started && !S.local) rows.push(...elsewhere().map(([key, node]) => [key, key, () => node]));
  const last = S.messages.at(-1)?.id;
  for (const m of S.messages) rows.push([m.id, JSON.stringify(depends(m)), () => build(m)]);
  if (S.started && !S.key && S.local) rows.push(["key", `key${S.rejected}`, () => keyAsk("I need your Sarvam API key to keep going.")]);
  if (!roomy.matches && !S.needs.length && ["work", "tick"].includes(S.guide)) rows.push(["guide", JSON.stringify([S.guide, S.tasks[0]?.id, S.brief]), () => h("div", {}, guide())]);
  if (S.busy) rows.push(["busy", `busy${S.doing}`, () => h("div", { class: "note working" }, S.doing || "Thinking")]);
  waiting().forEach((text, i) => rows.push([`q${i}`, text, () => h("div", { class: "me" }, h("span", {}, text))]));
  if (offline && waiting().length) rows.push(["qn", "qn", () => h("div", { class: "note" }, "I'll add this when your laptop is back.")]);
  if (ui.notice && !panel.open && !settingUp()) rows.push(["notice", JSON.stringify(ui.notice), () => ui.notice.again ? h("div", { class: "karma" }, micCard(ui.notice)) : talk(ui.notice, null, true)]);
  if (S.trouble && (S.key || !S.local)) rows.push(["trouble", S.trouble, () => talk(`${S.trouble} I'll keep trying.`, null, true)]);

  const keep = new Set(rows.map(([key]) => key));
  const spots = new Map(moves() ? [...drawn].map(([key, { node }]) => [key, node.getBoundingClientRect()]) : []);
  for (const move of slides) move.cancel();
  slides.clear();
  const gone = [];
  for (const [key, old] of drawn) if (!keep.has(key)) { gone.push(vanish(old.node, spots.get(key))); drawn.delete(key); }
  let before = null, added = false;
  for (const [key, sig, make] of rows) {
    let now = drawn.get(key);
    if (!now || now.sig !== sig || (force && now.sig !== sig)) {
      const node = make();
      if (now) replace(now.node, node); else added = true;
      now = { sig, node };
      drawn.set(key, now);
    }
    const spot = before ? before.nextSibling : thread.firstChild;
    if (spot !== now.node) thread.insertBefore(now.node, spot);
    before = now.node;
  }
  const end = before;
  if (end && (added || render.last !== last)) follow(() => { thread.scrollTop = end.offsetTop + end.offsetHeight + 18 - thread.clientHeight; });
  render.last = last;
  gone.forEach((place) => place?.());
  settle(rows, spots);

  const on = [...S.folders, ...S.apps].filter((x) => x.on).length;
  relabel($("status"), offline ? (S.local ? "Karma isn't running" : "Laptop asleep or offline")
    : !S.started ? "Not watching yet" : S.doing && !roomy.matches ? S.doing : S.paused ? "Paused" : !on ? "Not watching"
    : S.local ? `Watching ${on} ${on === 1 ? "place" : "places"}` : "Laptop connected");
  $("places").disabled = !S.started || offline || (roomy.matches && roomier.matches); // there the places are on screen already
  $("pause").hidden = !S.started;
  relabel($("pause"), S.paused ? "Start again" : "Pause");
  $("talk").disabled = !S.started || !S.key || offline;
  ready = true;
  for (const run of after) run();
}
/** Something to say at the end of the thread: words, or trouble with the microphone. */
export function notice(what) { ui.notice = what; render(true); }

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
    hush("Writing that down");
    try {
      const response = await fetch("/api/voice", { method: "POST", headers: { "Content-Type": type }, body: new Blob(parts, { type }) });
      const body = await response.json();
      if (response.ok) input.value = body.text; else { ui.notice = body.error; render(true); }
    } catch { ui.notice = "I couldn't reach your laptop."; render(true); }
    hush("Message Karma");
    buttons();
    input.focus();
  };
  recorder.start();
  $("mic").setAttribute("aria-pressed", "true");
  hush("Listening. Tap the mic to stop");
};

listen();
