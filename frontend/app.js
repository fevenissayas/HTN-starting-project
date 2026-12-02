"use strict";
// HTN search-tree visualizer. Talks to htn_starter/serve.py, which runs the real planner.

const SVG_NS = "http://www.w3.org/2000/svg";
const NODE_W = 196, NODE_H = 28, COL_W = 232, ROW_H = 38, PAD = 20;
const STATUS_TEXT = {
  plan: "Part of the final plan",
  failed: "Failed",
  backtracked: "Backtracked: applied, failed later, undone",
  rolledback: "Undone by backtracking",
  stuck: "Greedy committed here and gave up",
  skipped: "Not applicable (conditions not met)",
  abandoned: "Abandoned: the whole search failed",
  active: "Being explored at this step",
};
const KIND_TEXT = { compound: "compound task", primitive: "primitive action", method: "method" };

const $ = (sel) => document.querySelector(sel);
const app = {
  scenarios: [], data: null, step: 0, timer: null, planner: "htn",
  selected: null, els: new Map(), layout: null, zoom: 1, pending: null,
};

function svg(tag, attrs = {}, parent) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) {
    // Presentation attributes ignore CSS variables, so themed colours go through style.
    if (typeof v === "string" && v.startsWith("var(")) el.style.setProperty(k, v);
    else el.setAttribute(k, v);
  }
  if (parent) parent.appendChild(el);
  return el;
}
function html(tag, text, cls) {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (cls) el.className = cls;
  return el;
}
function brief(s) {
  return `at ${s.location} · wood ${s.wood} · rope ${s.rope} · store ${s.store_wood}w/${s.store_rope}r · ` +
    `bridge ${s.bridge_usable ? "usable" : "broken"} · raft ${s.raft_location || "none"} · ` +
    `supplies ${s.supplies_collected ? "collected" : "not collected"}`;
}

// ---------------------------------------------------------------- setup ---

async function init() {
  buildWorld();
  bindControls();
  try {
    const res = await fetch("/api/scenarios");
    if (!res.ok) throw new Error(res.statusText);
    const body = await res.json();
    app.scenarios = body.scenarios;
    fillScenarioSelect();
    for (const m of body.missions) $("#mission").append(new Option(m.replaceAll("_", " "), m));
    const hash = new URLSearchParams(location.hash.slice(1));
    $("#mission").value = body.missions.includes(hash.get("mission")) ? hash.get("mission") : "retrieve_supplies";
    if (hash.get("planner") === "greedy") setPlanner("greedy");
    if (hash.get("all") === "1") $("#showAll").checked = true;
    if (hash.has("step")) app.startStep = Number(hash.get("step")) - 1;
    const start = app.scenarios.findIndex((s) => s.name === (hash.get("scenario") || "02_bridge_repair"));
    $("#scenario").value = String(Math.max(start, 0));
    loadScenario();
  } catch (err) {
    showBanner("Could not reach the planner server. Start it from the project folder with " +
      "<code>python3 -m htn_starter.serve</code> and open the address it prints.");
  }
}

function showBanner(message) {
  const b = $("#banner");
  b.innerHTML = message;
  b.hidden = !message;
}

function fillScenarioSelect() {
  const sel = $("#scenario");
  sel.replaceChildren();
  const groups = { scenarios: "Provided scenarios", extra: "Extra scenarios" };
  for (const [key, label] of Object.entries(groups)) {
    const og = html("optgroup");
    og.label = label;
    app.scenarios.forEach((s, i) => { if (s.group === key) og.append(new Option(s.name, String(i))); });
    sel.append(og);
  }
  const custom = new Option("Custom state", "custom");
  custom.hidden = true;
  sel.append(custom);
}

function bindControls() {
  $("#scenario").addEventListener("change", loadScenario);
  $("#mission").addEventListener("change", runPlanner);
  document.querySelectorAll(".segmented button").forEach((b) => b.addEventListener("click", () => {
    setPlanner(b.dataset.planner);
    runPlanner();
  }));
  $("#showAll").addEventListener("change", () => { computeLayout(); renderAll(true); });
  $("#stateForm").addEventListener("input", () => {
    const custom = [...$("#scenario").options].find((o) => o.value === "custom");
    custom.hidden = false;
    $("#scenario").value = "custom";
    clearTimeout(app.pending);
    app.pending = setTimeout(runPlanner, 250);
  });
  $("#first").addEventListener("click", () => goTo(0));
  $("#prev").addEventListener("click", () => goTo(app.step - 1));
  $("#next").addEventListener("click", () => goTo(app.step + 1));
  $("#last").addEventListener("click", () => goTo(Infinity));
  $("#play").addEventListener("click", togglePlay);
  $("#slider").addEventListener("input", (e) => { stop(); goTo(Number(e.target.value)); });
  $("#speed").addEventListener("change", () => { if (app.timer) { stop(); play(); } });
  document.addEventListener("keydown", (e) => {
    if (e.target.closest("input, select, textarea")) return;
    const keys = { ArrowLeft: () => goTo(app.step - 1), ArrowRight: () => goTo(app.step + 1),
      Home: () => goTo(0), End: () => goTo(Infinity), " ": togglePlay };
    if (keys[e.key]) { e.preventDefault(); if (e.key !== " ") stop(); keys[e.key](); }
  });
  window.addEventListener("resize", () => { if (app.data) renderTree(false); });
}

function setPlanner(name) {
  app.planner = name;
  document.querySelectorAll(".segmented button").forEach((o) => {
    o.classList.toggle("on", o.dataset.planner === name);
    o.setAttribute("aria-checked", String(o.dataset.planner === name));
  });
}

function loadScenario() {
  const value = $("#scenario").value;
  if (value === "custom") return;
  fillForm(app.scenarios[Number(value)].state);
  runPlanner();
}

function fillForm(state) {
  const f = $("#stateForm").elements;
  for (const key of ["location", "wood", "rope", "store_wood", "store_rope"]) f[key].value = state[key];
  f.raft_location.value = state.raft_location || "";
  f.bridge_usable.checked = state.bridge_usable;
  f.supplies_collected.checked = state.supplies_collected;
}

function readForm() {
  const f = $("#stateForm").elements;
  const num = (k) => {
    const v = Number(f[k].value);
    if (!Number.isInteger(v) || v < 0) throw new Error(`${k.replace("_", " ")} must be a whole number of 0 or more`);
    return v;
  };
  return {
    location: f.location.value, wood: num("wood"), rope: num("rope"),
    store_wood: num("store_wood"), store_rope: num("store_rope"),
    bridge_usable: f.bridge_usable.checked, raft_location: f.raft_location.value || null,
    supplies_collected: f.supplies_collected.checked,
  };
}

// --------------------------------------------------------------- planner ---

async function runPlanner() {
  stop();
  let state;
  try { state = readForm(); } catch (err) { showResultError(err.message); return; }
  const payload = { state, mission: $("#mission").value, planner: app.planner };
  try {
    const res = await fetch("/api/plan", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload) });
    const body = await res.json();
    if (!res.ok) { showResultError(body.error || res.statusText); return; }
    showBanner("");
    app.data = body;
    app.selected = null;
    app.step = Number.isInteger(app.startStep) ? app.startStep : body.steps.length - 1;
    app.startStep = undefined;
    $("#slider").max = String(body.steps.length - 1);
    computeLayout();
    renderResult();
    renderAll(true);
  } catch (err) {
    showBanner("Lost contact with the planner server. Is <code>python3 -m htn_starter.serve</code> still running?");
  }
}

function showResultError(message) {
  const card = $("#result");
  card.replaceChildren(html("span", "Invalid state", "badge bad"), html("p", message, "result-meta"));
}

function renderResult() {
  const d = app.data, card = $("#result");
  card.replaceChildren();
  const head = html("div", undefined, "result-head");
  const title = html("h2", app.planner === "htn" ? "HTN result" : "Greedy result");
  let badge;
  if (d.limit) badge = html("span", "Search limit", "badge warn");
  else if (d.result === null) badge = html("span", "No plan (None)", "badge bad");
  else badge = html("span", d.result.length ? `Plan: ${d.result.length} actions` : "Plan: [] nothing to do", "badge ok");
  head.append(title, badge);
  card.append(head);

  const meta = [];
  if (d.limit) meta.push(`Stopped by safeguard: ${d.limit}. Not a proven failure.`);
  if (d.valid === true) meta.push("Validator replay: passed ✓");
  if (d.valid === false) meta.push(`Validator: ${d.validation_error}`);
  const sel = $("#scenario").value;
  if (sel !== "custom" && $("#mission").value === "retrieve_supplies") {
    const expected = app.scenarios[Number(sel)].expected_solvable;
    const agrees = (d.result !== null) === expected;
    meta.push(`Expected: ${expected ? "solvable" : "impossible"} ${agrees ? "✓ matches" : "✗ differs"}`);
  }
  const counts = {};
  for (const n of d.nodes) counts[n.status] = (counts[n.status] || 0) + 1;
  meta.push(`${d.nodes.length} nodes · ${counts.backtracked || 0} backtracks · ${d.steps.length} steps`);
  for (const m of meta) card.append(html("p", m, "result-meta"));

  if (d.result && d.result.length) {
    const ol = html("ol", undefined, "plan-list");
    for (const a of d.result) ol.append(html("li", a));
    card.append(ol);
  }
}

// ---------------------------------------------------------------- layout ---

function computeLayout() {
  const hide = !$("#showAll").checked;
  const nodes = app.data.nodes.filter((n) => !(hide && n.status === "skipped"));
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const kids = new Map();
  const roots = [];
  for (const n of nodes) {
    if (n.parent !== null && byId.has(n.parent)) {
      if (!kids.has(n.parent)) kids.set(n.parent, []);
      kids.get(n.parent).push(n);
    } else roots.push(n);
  }
  const pos = new Map();
  let row = 0, maxDepth = 0;
  const place = (n, depth) => {
    maxDepth = Math.max(maxDepth, depth);
    const children = kids.get(n.id) || [];
    children.forEach((c) => place(c, depth + 1));
    const y = children.length ? (pos.get(children[0].id).y + pos.get(children.at(-1).id).y) / 2 : row++ * ROW_H;
    pos.set(n.id, { x: depth * COL_W, y });
  };
  roots.forEach((r) => place(r, 0));
  app.layout = { nodes, byId, pos, width: (maxDepth * COL_W) + NODE_W + PAD * 2, height: Math.max(row, 1) * ROW_H + PAD * 2 };
}

// -------------------------------------------------------------- playback ---

function goTo(step) {
  if (!app.data) return;
  app.step = Math.max(0, Math.min(app.data.steps.length - 1, step));
  renderAll(false);
}

// Keep the current view in the URL so it can be bookmarked or shared.
function writeHash() {
  const sel = $("#scenario").value;
  const params = new URLSearchParams({
    scenario: sel === "custom" ? "custom" : app.scenarios[Number(sel)].name,
    mission: $("#mission").value, planner: app.planner, step: String(app.step + 1),
  });
  if ($("#showAll").checked) params.set("all", "1");
  history.replaceState(null, "", `#${params}`);
}
function togglePlay() { app.timer ? stop() : play(); }
function play() {
  if (!app.data) return;
  if (app.step >= app.data.steps.length - 1) app.step = -1;
  $("#play").textContent = "⏸ Pause";
  const tick = () => {
    if (app.step >= app.data.steps.length - 1) { stop(); return; }
    goTo(app.step + 1);
  };
  tick();
  app.timer = setInterval(tick, Number($("#speed").value));
}
function stop() {
  clearInterval(app.timer);
  app.timer = null;
  $("#play").textContent = "▶ Play";
}

function statusAt(n) {
  if (app.step < n.reveal) return null;
  return app.step >= n.resolve ? n.status : "active";
}

// ------------------------------------------------------------- rendering ---

function renderAll(fit) {
  app.step = Math.max(0, Math.min(app.data.steps.length - 1, app.step));
  const total = app.data.steps.length;
  writeHash();
  $("#slider").value = String(app.step);
  $("#stepLabel").textContent = `step ${app.step + 1} / ${total}`;
  renderTree(fit);
  const step = app.data.steps[app.step];
  $("#stepLine").textContent = step.line;
  const current = step.node !== null ? app.data.nodes.find((n) => n.id === step.node) : null;
  renderDetails(app.selected || current);
  // The final [plan] step carries no state; show the last state before it.
  const withState = app.data.steps.slice(0, app.step + 1).reverse().find((s) => s.state);
  drawWorld(withState ? withState.state : null);
}

function renderTree(fit) {
  const { nodes, pos, byId, width, height } = app.layout;
  const wrap = $("#treeWrap"), tree = $("#tree");
  if (fit) app.zoom = Math.max(0.55, Math.min(1, (wrap.clientWidth - 4) / width));
  tree.setAttribute("viewBox", `${-PAD} ${-PAD - ROW_H / 2} ${width} ${height}`);
  tree.setAttribute("width", String(width * app.zoom));
  tree.setAttribute("height", String(height * app.zoom));
  tree.replaceChildren();

  const currentId = app.data.steps[app.step].node;
  app.els = new Map();
  const edges = svg("g", {}, tree), layer = svg("g", {}, tree);

  for (const n of nodes) {
    const st = statusAt(n);
    if (!st) continue;
    const p = pos.get(n.id);
    if (n.parent !== null && byId.has(n.parent) && statusAt(byId.get(n.parent))) {
      const q = pos.get(n.parent);
      const x1 = q.x + NODE_W, x2 = p.x, mx = (x1 + x2) / 2;
      svg("path", { d: `M${x1},${q.y} C${mx},${q.y} ${mx},${p.y} ${x2},${p.y}`, class: `edge ed-${st}` }, edges);
    }
    const classes = ["node", n.kind];
    if (n.id === currentId) classes.push("current");
    if (app.selected && app.selected.id === n.id) classes.push("selected");
    const g = svg("g", { class: classes.join(" "), transform: `translate(${p.x},${p.y})`, tabindex: "0" }, layer);
    app.els.set(n.id, { g, node: n });
    const rx = n.kind === "method" ? NODE_H / 2 : 5;
    svg("rect", { class: `body st-${st}`, x: 0, y: -NODE_H / 2, width: NODE_W, height: NODE_H, rx }, g);
    if (n.id === currentId) svg("rect", { class: "ring", x: -5, y: -NODE_H / 2 - 5, width: NODE_W + 10, height: NODE_H + 10, rx: rx + 4 }, g);
    const label = svg("text", { x: 10, y: 0 }, g);
    const room = n.kind === "compound" ? 19 : 21;  // bold task names are wider
    label.textContent = n.name.length > room ? n.name.slice(0, room - 1) + "…" : n.name;
    const tag = svg("text", { x: NODE_W - 8, y: 0, "text-anchor": "end", class: "tag" }, g);
    tag.textContent = n.kind === "method" ? "method" : n.kind === "primitive" ? "action" : "task";
    const title = svg("title", {}, g);
    title.textContent = `${n.name} (${KIND_TEXT[n.kind]}): ${STATUS_TEXT[st]}`;
    g.addEventListener("click", () => { stop(); app.selected = n; goTo(n.reveal); });
    g.addEventListener("keydown", (e) => { if (e.key === "Enter") { stop(); app.selected = n; goTo(n.reveal); } });
    if (n.status === "backtracked") {
      g.addEventListener("mouseenter", () => highlightBranch(n.id));
      g.addEventListener("mouseleave", () => highlightBranch(null));
    }
  }

  if (currentId !== null && pos.has(currentId)) scrollIntoView(pos.get(currentId));
}

function highlightBranch(methodId) {
  for (const { g, node } of app.els.values()) {
    const inBranch = node.id === methodId || node.undone_by === methodId;
    g.classList.toggle("hl", methodId !== null && inBranch);
    g.classList.toggle("dim", methodId !== null && !inBranch);
  }
}

function scrollIntoView(p) {
  const wrap = $("#treeWrap");
  const x = (p.x + PAD) * app.zoom, y = (p.y + PAD + ROW_H / 2) * app.zoom;
  const margin = 60;
  const left = wrap.scrollLeft, top = wrap.scrollTop;
  let nx = left, ny = top;
  if (x < left + margin || x + NODE_W * app.zoom > left + wrap.clientWidth - margin) nx = x - wrap.clientWidth / 3;
  if (y < top + margin || y > top + wrap.clientHeight - margin) ny = y - wrap.clientHeight / 2;
  if (nx !== left || ny !== top) wrap.scrollTo({ left: Math.max(0, nx), top: Math.max(0, ny), behavior: "smooth" });
}

function renderDetails(n) {
  const box = $("#details");
  box.replaceChildren();
  if (!n) {
    box.append(html("p", "Click a node to inspect it.", "muted"));
    return;
  }
  const st = statusAt(n) || n.status;
  box.append(html("h3", `${n.name}`));
  box.append(html("div", `${KIND_TEXT[n.kind]}${n.kind === "method" ? ` of ${n.task}` : ""} · ${STATUS_TEXT[st]}`, "muted"));
  const dl = html("dl");
  const row = (k, v) => { dl.append(html("dt", k), html("dd", v)); };
  if (n.kind === "method" && n.subtasks) row("Subtasks", n.subtasks.length ? n.subtasks.join(" → ") : "[] nothing to do");
  row("Explored at", `step ${n.reveal + 1}`);
  row(n.kind === "primitive" && n.status !== "failed" ? "State after" : "State", brief(n.state));
  if (n.note && st === n.status) row("Why", n.note);
  if (n.undone_by !== undefined) {
    const m = app.data.nodes.find((o) => o.id === n.undone_by);
    if (m) row("Branch", `explored while trying ${m.task}.${m.name}, which was backtracked`);
  }
  box.append(dl);
}

// ----------------------------------------------------------------- world ---

const world = {};
const ACTOR_X = { camp: 120, riverbank: 290, island: 505 };

function buildWorld() {
  const w = $("#world");
  svg("rect", { x: 0, y: 0, width: 210, height: 190, fill: "var(--grass)" }, w);
  svg("rect", { x: 210, y: 0, width: 150, height: 190, fill: "var(--bank)" }, w);
  svg("rect", { x: 360, y: 0, width: 80, height: 190, fill: "var(--water)" }, w);
  svg("rect", { x: 440, y: 0, width: 200, height: 190, fill: "var(--sand)" }, w);
  for (const [x, t] of [[105, "Camp"], [285, "Riverbank"], [400, "River"], [540, "Island"]]) {
    svg("text", { x, y: 18, "text-anchor": "middle", class: "zone-label" }, w).textContent = t;
  }
  // tent
  svg("path", { d: "M20,82 L48,40 L76,82 Z", fill: "var(--panel)", stroke: "var(--ink)", "stroke-width": 1.5 }, w);
  svg("path", { d: "M48,82 L48,58", stroke: "var(--ink)", "stroke-width": 1.5 }, w);
  // camp store
  svg("rect", { x: 100, y: 40, width: 104, height: 42, rx: 4, fill: "var(--panel)", stroke: "var(--ink)", "stroke-width": 1.2 }, w);
  svg("text", { x: 154, y: 56, "text-anchor": "middle", class: "zone-label" }, w).textContent = "store";
  world.store = svg("text", { x: 154, y: 73, "text-anchor": "middle" }, w);
  // bridge
  world.bridgeOk = svg("g", {}, w);
  svg("rect", { x: 350, y: 92, width: 100, height: 14, fill: "var(--wood)", rx: 2 }, world.bridgeOk);
  for (let x = 360; x < 450; x += 12) svg("line", { x1: x, y1: 92, x2: x, y2: 106, stroke: "var(--bank)", "stroke-width": 1 }, world.bridgeOk);
  world.bridgeBroken = svg("g", {}, w);
  svg("rect", { x: 350, y: 92, width: 30, height: 14, fill: "var(--wood)", rx: 2, transform: "rotate(8 365 99)" }, world.bridgeBroken);
  svg("rect", { x: 420, y: 92, width: 30, height: 14, fill: "var(--wood)", rx: 2, transform: "rotate(-8 435 99)" }, world.bridgeBroken);
  svg("text", { x: 400, y: 104, "text-anchor": "middle", fill: "var(--failed)", "font-weight": 700 }, world.bridgeBroken).textContent = "✕";
  // raft
  world.raft = svg("g", { class: "actor" }, w);
  svg("rect", { x: -16, y: -6, width: 32, height: 12, fill: "var(--wood)", rx: 3 }, world.raft);
  svg("line", { x1: -6, y1: -6, x2: -6, y2: 6, stroke: "var(--bank)" }, world.raft);
  svg("line", { x1: 6, y1: -6, x2: 6, y2: 6, stroke: "var(--bank)" }, world.raft);
  // supplies crate on the island
  world.crate = svg("g", {}, w);
  svg("rect", { x: 588, y: 120, width: 28, height: 24, fill: "var(--wood)", rx: 2 }, world.crate);
  svg("text", { x: 602, y: 158, "text-anchor": "middle", class: "zone-label" }, world.crate).textContent = "supplies";
  // character
  world.actor = svg("g", { class: "actor" }, w);
  svg("circle", { cx: 0, cy: -30, r: 8, fill: "var(--accent)" }, world.actor);
  svg("path", { d: "M0,-22 L0,0 M-10,-14 L10,-14 M0,0 L-8,14 M0,0 L8,14", stroke: "var(--accent)", "stroke-width": 3, "stroke-linecap": "round", fill: "none" }, world.actor);
  world.carried = svg("g", {}, world.actor);
  svg("rect", { x: 10, y: -12, width: 14, height: 12, fill: "var(--wood)", rx: 2 }, world.carried);
  world.inventory = svg("text", { x: 0, y: 34, "text-anchor": "middle" }, world.actor);
}

function drawWorld(s) {
  if (!s) return;
  world.store.textContent = `${s.store_wood} wood · ${s.store_rope} rope`;
  world.bridgeOk.style.display = s.bridge_usable ? "" : "none";
  world.bridgeBroken.style.display = s.bridge_usable ? "none" : "";
  world.raft.style.display = s.raft_location ? "" : "none";
  if (s.raft_location) world.raft.style.transform = `translate(${s.raft_location === "island" ? 420 : 380}px,150px)`;
  world.crate.style.display = s.supplies_collected ? "none" : "";
  world.carried.style.display = s.supplies_collected ? "" : "none";
  world.actor.style.transform = `translate(${ACTOR_X[s.location]}px,${s.location === "island" ? 130 : 138}px)`;
  world.inventory.textContent = `wood ${s.wood} · rope ${s.rope}`;
}

init();
