const $ = (id) => document.getElementById(id);
const thread = $("thread");
const PETAL = "M100 97C74 50 71 26 100 4C129 26 126 50 100 97Z";
let S = null; // what the laptop last told us
let offline = false;
const ui = { open: {}, editing: {}, lines: {}, sent: {}, picked: null, browse: null, adding: null, notice: "" };

/* ---------- building blocks ---------- */

function h(tag, props = {}, ...children) {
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
const icon = (d, size = 20, extra = {}) =>
  h("svg", { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", "stroke-width": 2, "stroke-linecap": "round", "stroke-linejoin": "round", "aria-hidden": "true", ...extra }, h("path", { d }));
const ICONS = {
  mic: "M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3",
  send: "M12 20V5M5.5 11.5L12 5l6.5 6.5",
  down: "M6 9l6 6 6-6",
  right: "M9 6l6 6-6 6",
  cross: "M5 5l14 14M19 5L5 19",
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
const pill = (text, onclick, main = false, extra = {}) => h("button", { type: "button", class: main ? "pill main" : "pill", onclick, ...extra }, text);
const glass = (text, onclick) => pill(text, onclick, false, { class: "pill glass" });
const link = (text, onclick) => h("button", { type: "button", class: "link", onclick }, text);
const cross = (label, onclick) => h("button", { type: "button", class: "icon", "aria-label": label, onclick }, icon(ICONS.cross, 14, { "stroke-width": 2.6 }));
const time = (at) => new Date(at * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const mark = (met) =>
  h("svg", { width: 24, height: 24, viewBox: "0 0 24 24", role: "img", "aria-label": met ? "Done" : "Not done yet" },
    h("circle", { cx: 12, cy: 12, r: 10.8, fill: met ? "var(--done)" : "none", stroke: met ? "var(--done)" : "var(--line)", "stroke-width": 2 }),
    met && h("path", { d: "M7.4 12.4l3.2 3.2L16.8 9", fill: "none", stroke: "#fff", "stroke-width": 2.3, "stroke-linecap": "round", "stroke-linejoin": "round" }));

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

function taskRow(task, key, startOpen) {
  const open = ui.open[key] ?? !!startOpen;
  const edits = ui.editing[key];
  const toggle = () => {
    ui.open[key] = !open;
    delete ui.editing[key];
    render();
    if (!open) document.querySelector(`[data-task="${key}"]`)?.scrollIntoView({ block: "nearest" });
  };
  const { from, age } = growth(task);
  const row = h("div", { class: "task", "data-task": key },
    h("button", { type: "button", class: "head", "aria-expanded": String(open), onclick: toggle },
      flower(54, task.met / task.checks.length, from, age),
      h("span", {}, h("b", {}, task.name), h("span", { class: "mut" }, task.status)),
      icon(ICONS.down, 18, { class: "turn" })));
  if (!open) return row;
  const body = h("div", { class: "body" });
  if (edits) {
    edits.forEach((check, i) => body.append(h("div", { class: "edit" },
      h("input", { class: "field", "aria-label": `Check ${i + 1}`, placeholder: "What would prove it?", value: check.text, maxlength: 120, oninput: (e) => { check.text = e.target.value; } }),
      cross(`Remove check ${i + 1}`, () => { edits.splice(i, 1); render(); }))));
    body.append(h("div", { class: "row" },
      pill("Save", async () => { if (await act("edit", { task: task.id, checks: edits })) { delete ui.editing[key]; render(); } }, true),
      pill("Add a check", () => { edits.push({ text: "" }); render(); }),
      pill("Cancel", () => { delete ui.editing[key]; render(); })));
  } else {
    for (const check of task.checks) {
      body.append(h("div", { class: "check" }, mark(check.met),
        h("div", {}, h("b", {}, check.text), h("div", { class: "mut" }, check.proof)),
        glass(check.met ? "That's wrong" : "Mark done", () => act("flip", { task: task.id, check: check.id }))));
    }
    const next = task.checks.find((c) => !c.met);
    body.append(h("div", { class: "mut" }, `Looking in: ${task.where}`),
      h("div", { class: "row" },
        next && pill("Draft it for me", () => act("draft", { task: task.id, check: next.id }), true, { disabled: S.busy }),
        pill("Edit checks", () => { ui.editing[key] = task.checks.map((c) => ({ id: c.id, text: c.text })); render(); }),
        pill("Delete task", () => act("delete", { task: task.id }))));
  }
  row.append(body);
  return row;
}
function removedRow() {
  return S.removed && h("div", { class: "task pad" },
    h("div", { class: "undo" }, h("span", { class: "mut" }, `Deleted "${S.removed}"`), glass("Undo", () => act("restore"))));
}
function draftCard(m) {
  const local = (ui.lines[m.id] ??= { name: m.name, checks: [...m.checks], target: m.options[0].path });
  const ready = local.checks.some((c) => c.trim());
  const go = pill("Looks right", () => act("confirm", { message: m.id, ...local }), true, { disabled: !ready });
  const hint = h("div", { class: "mut", hidden: ready }, "Add at least one check, so I know what to look for.");
  const watch = () => { const ok = local.checks.some((c) => c.trim()); go.disabled = !ok; hint.hidden = ok; };
  return h("div", { class: "card pad" },
    h("input", { class: "field", "aria-label": "Task", value: local.name, maxlength: 80, oninput: (e) => { local.name = e.target.value; } }),
    h("h2", {}, "It's done when"),
    local.checks.map((text, i) => h("div", { class: "edit" },
      h("input", { class: "field", "aria-label": `Check ${i + 1}`, placeholder: "What would prove it?", value: text, maxlength: 120, oninput: (e) => { local.checks[i] = e.target.value; watch(); } }),
      cross(`Remove check ${i + 1}`, () => { local.checks.splice(i, 1); render(true); }))),
    hint,
    h("label", { class: "stack" }, h("span", { class: "mut" }, "Where should I look?"),
      (() => {
        const select = h("select", { class: "field", onchange: (e) => { local.target = e.target.value; } }, m.options.map((o) => h("option", { value: o.path }, o.label)));
        select.value = local.target;
        return select;
      })()),
    h("div", { class: "row" }, go, pill("Add a check", () => { local.checks.push(""); render(true); }), pill("Not a task", () => act("drop", { message: m.id }))));
}
function suggestionCard(m) {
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
  return h("div", { class: "card pad" },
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
    return h("div", { class: "line" },
      h("button", { type: "button", class: "sent", "aria-expanded": String(!!open), onclick: () => { ui.sent[x.id] = !open; render(); } },
        h("span", {}, h("b", {}, x.what), h("span", { class: "mut" }, `${x.why}, ${x.model}`)), h("time", { class: "mut" }, time(x.at))),
      open && h("pre", {}, x.body || "The recording isn't kept."));
  })));
}
function placesCard(m) {
  if (ui.adding === m.id) return folderCard(false);
  return h("div", { class: "card pad" }, S.folders.map((f) =>
    h("label", { class: "pick line" }, h("span", {}, f.label, f.full && h("span", { class: "mut" }, " Too many files to follow the deepest ones")), h("input", { type: "checkbox", checked: f.on, onchange: () => act("toggle_folder", { path: f.path }) }))),
    S.local && S.notify.able && h("label", { class: "pick line" }, h("span", {}, "Desktop notifications"), h("input", { type: "checkbox", checked: S.notify.on, onchange: () => act("notify") })),
    S.local && h("div", { class: "row" }, pill("Add a folder", () => { ui.adding = m.id; ui.picked = ui.browse = null; render(); })));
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
function folderCard(first = true) {
  ui.picked ??= new Map(S.folders.map((f) => [f.path, f.label]));
  if (!ui.browse) { browse(); return h("div", { class: "card pad mut" }, "Looking for your folders"); }
  const b = ui.browse, n = ui.picked.size;
  const flip = (f) => { ui.picked.has(f.path) ? ui.picked.delete(f.path) : ui.picked.set(f.path, `${b.label}/${f.name}`); render(true); };
  return h("div", { class: "card pad" },
    h("div", { class: "edit" }, h("h2", {}, b.label), !b.home && link("Back", () => browse(b.up))),
    h("div", { class: "scroll" }, b.folders.length ? b.folders.map((f) => h("div", { class: "folder line" },
      h("label", { class: "pick" }, h("input", { type: "checkbox", checked: ui.picked.has(f.path), onchange: () => flip(f) }), h("span", {}, f.name)),
      h("button", { type: "button", class: "icon", "aria-label": `Open ${f.name}`, onclick: () => browse(f.path) }, icon(ICONS.right, 18))))
      : h("div", { class: "mut" }, "No folders in here.")),
    n > 0 && h("div", { class: "mut" }, `Picked: ${[...ui.picked.values()].join(", ")}`),
    h("div", { class: "row" }, pill(n ? `Watch ${n === 1 ? "this folder" : `these ${n} folders`}` : "Pick at least one", async () => {
      if (!(await act("folders", { paths: [...ui.picked.keys()] }))) return;
      ui.adding = ui.picked = ui.browse = null;
      if (first) await act("begin"); else render();
    }, true, { disabled: !n }), !first && pill("Cancel", () => { ui.adding = ui.picked = ui.browse = null; render(); })));
}
const keyAsk = (text) => talk(S.rejected ? "Paste another API key to keep going." : text, keyCard());

/* ---------- the thread ---------- */

const talk = (text, card, error) => h("div", { class: `karma stack${error ? " error" : ""}` }, text && h("p", {}, text), card);
const tries = (...texts) => h("div", { class: "row" }, texts.map((x) => pill(x, () => say(x))));
const HELP = [
  ["I tick it off, with proof", "A file you saved or a commit has to show it's done. If I'm not sure, I ask."],
  ["I can draft what's missing", "Once part of a task is done. It goes in your file only when you tap Add."],
  ["I only look in the folders you pick", "I can't see websites, email or calls. For those, open the task and tap Mark done."],
];
function build(m) {
  if (m.role === "user") return h("div", { class: "me" }, h("span", {}, m.text));
  const task = m.task && S.tasks.find((t) => t.id === m.task);
  switch (m.kind) {
    case "draft": return talk(m.text, draftCard(m));
    case "list": return talk(m.text, h("div", { class: "card" }, S.tasks.map((t) => taskRow(t, `${m.id}:${t.id}`)), removedRow()));
    case "task": return talk(m.text, task ? h("div", { class: "card" }, taskRow(task, m.id, m.open)) : S.removed && h("div", { class: "card" }, removedRow()));
    case "finished": return talk(m.text, h("div", { class: "stack" }, fullBloom(task), task && h("div", { class: "card" }, taskRow(task, m.id))));
    case "suggestion": return talk(m.text, suggestionCard(m));
    case "ask": return talk(m.text, m.answer ? h("div", { class: "mut" }, m.answer) : task && h("div", { class: "row" },
      pill("Yes, it's done", () => act("answer", { message: m.id, yes: true }), true), pill("Not yet", () => act("answer", { message: m.id, yes: false }))));
    case "sent": return talk(m.text, sentCard());
    case "places": return talk(m.text, placesCard(m));
    case "examples": return talk(m.text, tries("Update my resume", "Finish my README"));
    case "help": return talk(m.text, h("div", { class: "stack" },
      h("div", { class: "card pad" }, HELP.map(([what, more]) => h("div", {}, h("b", {}, what), h("div", { class: "mut" }, more)))),
      S.started && tries("Update my resume", "Finish my README", "What's on my list?")));
    default: return talk(m.text, null, m.error);
  }
}
function depends(m) {
  // Whatever this message draws from. It is redrawn only when this changes, so typing is never interrupted.
  const own = Object.entries(ui.open).filter(([k]) => k.startsWith(m.id));
  const edits = Object.entries(ui.editing).filter(([k]) => k.startsWith(m.id)).map(([k, v]) => [k, v.length]);
  if (m.kind === "draft") return [m, ui.lines[m.id]?.checks.length];
  if (m.kind === "list") return [m, S.tasks, S.removed, S.busy, own, edits];
  if (["task", "finished", "ask"].includes(m.kind)) return [m, S.tasks.find((t) => t.id === m.task), S.removed, S.busy, own, edits];
  if (m.kind === "suggestion") return [m, S.suggestions[m.suggestion], ui.editing["s" + m.suggestion] === undefined];
  if (m.kind === "help") return [m, S.started];
  if (m.kind === "sent") return [m, S.sent.map((x) => x.id), ui.sent];
  if (m.kind === "places") return [m, S.folders, S.notify, ui.adding === m.id && [ui.browse?.path, [...(ui.picked?.keys() ?? [])]]];
  return m;
}
function setup() {
  const welcome = [
    ["w1", talk("Hi, I'm Karma, the to-do list you never have to update.")],
    ["w2", talk("Tell me what you need to do, then just do it. I'll notice when it's finished and tick it off, with proof.")],
  ];
  if (!S.local) return [...welcome, ["w3", talk("Finish setting me up on your laptop, then come back here.")]];
  if (!S.key) return [...welcome, ["key", keyAsk("I think with Sarvam's models. Paste your API key to start.")]];
  return [...welcome, ["folders", talk("Where may I look? I see nothing outside the folders you pick.", folderCard())]];
}
const drawn = new Map();
function render(force = false) {
  if (!S) { if (offline) $("status").textContent = "Can't reach Karma"; return; }
  const rows = [];
  if (!S.started) rows.push(...setup().map(([key, node]) => [key, `${key}${S.key}${ui.browse?.path}${[...(ui.picked?.keys() ?? [])]}`, () => node]));
  const last = S.messages.at(-1)?.id;
  for (const m of S.messages) rows.push([m.id, JSON.stringify(depends(m)), () => build(m)]);
  if (S.started && !S.key && S.local) rows.push(["key", `key${S.rejected}`, () => keyAsk("I need your Sarvam API key to keep going.")]);
  if (S.busy) rows.push(["busy", "busy", () => h("div", { class: "note" }, "Thinking")]);
  waiting().forEach((text, i) => rows.push([`q${i}`, text, () => h("div", { class: "me" }, h("span", {}, text))]));
  if (offline && waiting().length) rows.push(["qn", "qn", () => h("div", { class: "note" }, "I'll add this when your laptop is back.")]);
  if (ui.notice) rows.push(["notice", ui.notice, () => talk(ui.notice, null, true)]);
  if (S.trouble && (S.key || !S.local)) rows.push(["trouble", S.trouble, () => talk(`${S.trouble} I'll keep trying.`, null, true)]);

  const keep = new Set(rows.map(([key]) => key));
  for (const [key, old] of drawn) if (!keep.has(key)) { old.node.remove(); drawn.delete(key); }
  let before = null, added = false;
  for (const [key, sig, make] of rows) {
    let now = drawn.get(key);
    if (!now || now.sig !== sig || (force && now.sig !== sig)) {
      const node = make();
      if (now) now.node.replaceWith(node); else added = true;
      now = { sig, node };
      drawn.set(key, now);
    }
    const spot = before ? before.nextSibling : thread.firstChild;
    if (spot !== now.node) thread.insertBefore(now.node, spot);
    before = now.node;
  }
  if (added || render.last !== last) thread.scrollTop = thread.scrollHeight;
  render.last = last;

  const on = S.folders.filter((f) => f.on).length;
  $("status").textContent = offline ? (S.local ? "Karma isn't running" : "Laptop asleep or offline")
    : !S.started ? "Not watching yet" : S.paused ? "Paused" : !on ? "Not watching"
    : S.local ? `Watching ${on} ${on === 1 ? "place" : "places"}` : "Laptop connected";
  $("places").disabled = !S.started || offline;
  $("pause").hidden = !S.started;
  $("pause").textContent = S.paused ? "Start again" : "Pause";
}

/* ---------- header and composer ---------- */

const system = matchMedia("(prefers-color-scheme: dark)");
const chosen = () => { try { return localStorage.getItem("karma-theme"); } catch { return null; } };
function theme() {
  const dark = (chosen() ?? (system.matches ? "dark" : "light")) === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  $("theme").setAttribute("aria-label", dark ? "Use light theme" : "Use dark theme");
  $("theme").replaceChildren(icon(dark ? ICONS.sun : ICONS.moon, 21, { "stroke-width": 1.8 }));
}
function fadeTheme() {
  // Gradients can't be animated, so the whole old screen fades into the new one.
  if (!document.startViewTransition || matchMedia("(prefers-reduced-motion: reduce)").matches) return theme();
  document.startViewTransition(theme).ready.catch(() => {}); // cut short by a second click or a hidden window: the theme still changes
}
$("theme").onclick = () => {
  try { localStorage.setItem("karma-theme", document.documentElement.dataset.theme === "dark" ? "light" : "dark"); } catch { /* private mode */ }
  fadeTheme();
};
system.addEventListener("change", fadeTheme);
theme();
$("mic").append(icon(ICONS.mic, 20, { "stroke-width": 1.8 }));
$("send").append(h("span", {}, icon(ICONS.send, 17, { "stroke-width": 2.4 })));
$("pause").onclick = () => act("pause");
$("places").onclick = () => act("places");

const input = $("message");
const canRecord = window.isSecureContext && navigator.mediaDevices && window.MediaRecorder;
function buttons() {
  const typed = !!input.value.trim();
  $("send").hidden = !typed;
  $("mic").hidden = typed || !canRecord;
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

let recorder = null;
function hush(text) { input.placeholder = text; }
$("mic").onclick = async () => {
  if (recorder) { recorder.stop(); return; }
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch { ui.notice = "I need permission to use the microphone."; render(true); return; }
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
