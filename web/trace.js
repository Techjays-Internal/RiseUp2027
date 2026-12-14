// Agent trace dashboard. Polls the traces kept by app/tracing.py and the memory in app/memory.py, and draws
// five views: overview (the architecture, lit by the current turn only), graph (one turn, step by step),
// memory (retrieval gate · procedural · semantic · episodic · consolidation), tools, and harness (Week 2).

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const AGENTS = ["discovery", "orders", "support", "general"];
const AGENT_NAME = { discovery: "Discovery", orders: "Cart & orders", support: "Support", general: "General" };
const PILLARS = ["procedural", "semantic", "episodic"];
const ms = (n) => (n == null ? "…" : n >= 1000 ? (n / 1000).toFixed(1) + "s" : Math.round(n) + "ms");
const kfmt = (n) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n || 0));
const clock = (t) => new Date(t).toTimeString().slice(0, 8);
const clip = (v, n = 140) => { const s = v == null ? "" : typeof v === "string" ? v : JSON.stringify(v); return s.length > n ? s.slice(0, n) + "…" : s; };

// Memory events are harness spans: harness="memory", memory=gate|semantic|episodic|procedural|session|consolidation,
// op=read|write, used=true|false (app/context.py, app/agent.py).
const memSpans = (d, p, op) => (d ? d.spans.filter((s) => s.kind === "harness" && s.memory === p && (!op || s.op === op)) : []);
const planOf = (t) => (t && t.plan && t.plan.length ? t.plan : t && t.intent && t.intent !== "error" ? [t.intent] : []);
function memStats() {
  const m = state.mem;
  if (!m) return { facts: 0, episodes: 0, skills: 0, playbooks: 0, queued: 0, every: 6 };
  return { facts: Object.keys(m.facts).length, episodes: m.episodes.length, skills: m.procedural.filter((p) => p.kind === "skill").length,
    playbooks: m.procedural.filter((p) => p.kind !== "skill").length, queued: m.pending.length, every: m.consolidate_every };
}

// The six harness parts (app/harness.py mark()), in the order a turn meets them.
const HARNESS = [
  ["plan", "Plan + handoff", "splits the message into steps, hands each to one specialist"],
  ["context", "Context builder", "retrieve → rank → resolve → assemble, before every LLM call"],
  ["memory", "Memory", "retrieval gate · semantic · episodic · procedural · consolidation"],
  ["budget", "Budget", "caps on LLM calls, tool calls and cost · loop detection"],
  ["tools", "Tool hardening", "schema check · timeout · retries · error envelope"],
  ["guardrail", "Guardrail", "confirm writes · untrusted tool output · grounding"],
];
const WHY = {
  plan: "Week 1 router picked one specialist, so 'which can I return? also add a mouse' did only half.",
  context: "The whole chat was resent every call; long chats grow without limit and 'the first one' breaks once trimmed.",
  memory: "Memory was lost on restart and nothing carried between chats (budget, recipient, what was looked at).",
  budget: "recursion_limit counted graph steps, not tool calls or money; the same call could repeat.",
  tools: "A negative quantity gave a negative cart total; one gateway blip failed the turn; errors were raw text.",
  guardrail: "'buy it' could check out at once; product text could carry instructions; nothing checked the reply.",
};
const OUTCOME = { pass: "✓", acted: "◆", retry: "↻", blocked: "■", fail: "✗", stop: "■" };
const hpill = (h, text) => `<span class="hpill h-${esc(h)}">${esc(text)}</span>`;
const opill = (o) => `<span class="opill o-${esc(o || "pass")}">${OUTCOME[o] || "·"} ${esc(o || "pass")}</span>`;
const checks = (kind) => state.traces.flatMap((t) => (t.checks || []).filter((c) => c.kind === kind).map((c) => ({ ...c, trace: t.id })));

const parseHash = () => {
  const h = location.hash.slice(1) || "overview";
  if (/^[0-9a-f]{32}$/.test(h)) return { view: "graph", tab: "", focus: h }; // store page links a turn as /trace#<id>
  const [view, tab = ""] = h.split("/");
  return { view, tab };
};

const state = {
  ...parseHash(),
  topo: null,
  mem: null,
  traces: [],
  details: new Map(),
  focusId: null,
  replay: { step: -1, playing: false, timer: null },
  seen: { id: null, at: {} }, // overview: when each part was first used in the current turn (for the short glow)
  updated: Date.now(),
  sig: "",
};
if (state.focus) state.focusId = state.focus;

// ---------------- data ----------------

async function poll() {
  try {
    const [traces, mem] = await Promise.all([fetch("/api/traces?limit=100").then((r) => r.json()), fetch("/api/memory").then((r) => r.json())]);
    state.traces = traces;
    state.mem = mem;
    state.updated = Date.now();
    const need = new Set(state.traces.filter((t) => t.status === "running").map((t) => t.id));
    const cur = currentTurn();
    if (cur) need.add(cur.id);
    if (state.focusId) need.add(state.focusId);
    const f = focusTrace();
    if (f) need.add(f.id);
    for (const id of need) {
      const cached = state.details.get(id);
      const summary = state.traces.find((t) => t.id === id);
      if (cached && cached.status !== "running" && summary && summary.status !== "running") continue;
      const res = await fetch(`/api/traces/${id}`);
      if (res.ok) state.details.set(id, await res.json());
    }
  } catch { /* server restarting; try again */ }
  render();
}

const chatTurns = () => state.traces.filter((t) => t.kind === "chat");
// The turn the overview shows: the running one, else the latest shopper turn or card click. Consolidation runs
// are background work, not turns.
const currentTurn = () => state.traces.find((t) => t.status === "running" && t.kind !== "consolidation")
  || state.traces.find((t) => t.kind !== "consolidation");

// ---------------- shell ----------------

function render(force) {
  const m = memStats();
  $("navTurns").textContent = chatTurns().length || "";
  $("navMemory").textContent = state.mem ? m.facts + m.episodes + m.skills : "";
  $("navTools").textContent = state.topo ? state.topo.tools.length : "";
  $("navHarness").textContent = checks("harness").filter((c) => c.outcome && c.outcome !== "pass").length || "";
  document.querySelectorAll(".side nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === state.view));
  const lit = state.view === "overview" ? JSON.stringify(turnParts()) : "";
  const sig = JSON.stringify([state.view, state.tab, state.traces, state.mem, lit, state.focusId, state.replay.step, state.replay.playing,
    [...state.details.values()].map((d) => [d.id, d.spans.length, d.status, d.spans.filter((s) => !s.end).length])]);
  const status = `<div class="status"><span class="dot"></span>live · updated ${Math.round((Date.now() - state.updated) / 1000)}s ago · ${chatTurns().length} turns</div>`;
  if (sig === state.sig && !force) {
    const s = document.querySelector(".status");
    if (s) s.outerHTML = status;
    return;
  }
  state.sig = sig;
  const view = { overview, graph, memory: memoryView, tools: toolsView, harness: harnessView }[state.view] || overview;
  const scroll = window.scrollY;
  $("main").innerHTML = view(status);
  window.scrollTo(0, scroll);
}

window.addEventListener("hashchange", () => {
  Object.assign(state, { focus: undefined }, parseHash());
  if (state.focus) { state.focusId = state.focus; state.replay.step = -1; }
  render(true); window.scrollTo(0, 0);
});
window.go = (h) => { location.hash = h; };

// ---------------- overview ----------------

function overview(status) {
  const chats = chatTurns();
  const done = chats.filter((t) => t.status !== "running");
  const avg = done.length ? done.reduce((n, t) => n + t.duration_ms, 0) / done.length : 0;
  const m = memStats();
  const gated = chats.filter((t) => t.gate != null);
  const retrieve = gated.filter((t) => t.gate).length;
  const pct = gated.length ? Math.round((retrieve / gated.length) * 100) : 0;
  const cur = currentTurn();
  const d = cur && state.details.get(cur.id);
  return `
    <h1 class="title">Overview</h1>${status}
    <div class="tiles">
      <div class="tile"><div class="label">Turns</div><div class="v">${chats.length}</div></div>
      <div class="tile"><div class="label">Avg turn</div><div class="v">${ms(avg)}</div></div>
      <div class="tile"><div class="label">Tool calls</div><div class="v">${state.traces.reduce((n, t) => n + t.tools.length, 0)}</div></div>
      <div class="tile"><div class="label">Facts</div><div class="v gold">${m.facts}</div></div>
      <div class="tile"><div class="label">Episodes</div><div class="v">${m.episodes}</div></div>
      <div class="tile"><div class="label">Skills · playbooks</div><div class="v">${m.skills} · ${m.playbooks}</div></div>
    </div>

    <h4 class="section">Retrieval gate — the hero decision</h4>
    <div class="split"><div><span class="label">Skip</span><b>${gated.length ? 100 - pct : 0}%</b></div>
      <div><span class="label">Retrieve</span><b style="color:var(--gold)">${pct}%</b></div><span class="of">of ${gated.length} turn${gated.length === 1 ? "" : "s"}</span></div>
    <div class="splitbar"><i style="width:${pct}%"></i></div>
    <div class="note">The planner decides it in the same LLM call that makes the plan (<code>"memory": true</code>). Closed: the specialists get no profile facts or past sessions, so old context can't bias a self-contained request. Playbooks and skills are rules, always matched.</div>

    <h4 class="section">Architecture — click any box</h4>
    ${architecture(d)}

    <h4 class="section">${cur && cur.status === "running" ? "This turn" : "Latest turn"}</h4>
    ${d ? latestTurn(d) : `<div class="empty">No turns yet. Ask something in the <a href="/" target="_blank">store</a> and watch this page.</div>`}`;
}

// The parts of the system the current turn has used ("on"), and the ones working right now ("live").
// Worked out from this turn's spans only, so every new turn starts dark and lights up as it goes.
function turnParts() {
  const t = currentTurn();
  const d = t && state.details.get(t.id);
  if (!d) return { id: null, on: [], live: [], agent: null };
  const at = {};
  const by = Object.fromEntries(d.spans.map((s) => [s.id, s]));
  const use = (p, when) => { at[p] = Math.min(at[p] ?? Infinity, when); };
  const partsOf = (s) => {
    if (s.kind === "request") return ["gateway"];
    if (s.kind === "orchestrator") return ["wm", "orch"];
    if (s.kind === "agent") return ["agents", `agent:${s.agent}`];
    if (s.kind === "llm") return ["llmx", (by[s.parent] || {}).kind === "orchestrator" ? "orch" : "agents"];
    if (s.kind === "tool") return ["tools", "mcp", `tool:${s.name}`];
    if (s.kind === "mcp") return ["tools", "mcp"];
    if (s.kind === "ui" && s.name.startsWith("Card button")) return ["tools", "mcp", "apps", `tool:${s.tool}`];
    if (s.kind === "ui") return ["apps"];
    if (s.kind !== "harness") return [];
    if (s.harness === "plan" && s.name.startsWith("Handoff")) return ["orch"];
    if (s.harness === "context") return ["ctx", s.name.includes("· planner") ? "ctx:orch" : "ctx:agents"];
    if (s.harness !== "memory") return [];
    if (s.memory === "gate") return s.used ? ["gate", "gate:retrieve"] : ["gate"];
    if (PILLARS.includes(s.memory)) return s.used ? [s.memory, `${s.op === "write" ? "write" : "read"}:${s.memory}`] : [];
    if (s.memory === "consolidation") return s.used ? ["save", "consolidation"] : ["save"];
    if (s.memory === "session") return ["wm"];
    return [];
  };
  for (const s of d.spans) partsOf(s).forEach((p) => use(p, s.start));
  if (d.status !== "running") { use("reply", d.ended); use("trace", d.ended); }
  const live = new Set();
  if (d.status === "running") {
    const open = d.spans.filter((s) => s.end == null && s.kind !== "request").sort((a, b) => b.start - a.start)[0];
    (open ? partsOf(open) : ["gateway"]).forEach((p) => live.add(p));
  }
  // steps like a tool call or a memory lookup take a few ms, shorter than one refresh: glow them briefly
  const now = Date.now();
  if (state.seen.id !== d.id) state.seen = { id: d.id, at: {} };
  for (const p of Object.keys(at)) {
    if (!(p in state.seen.at)) state.seen.at[p] = now;
    if (now - state.seen.at[p] < 1500 && (d.status === "running" || now - (d.ended || 0) < 3000)) live.add(p);
  }
  if (state.traces.some((x) => x.kind === "consolidation" && x.status === "running")) live.add("consolidation");
  return { id: d.id, on: Object.keys(at).sort(), live: [...live].sort(), agent: planOf(d).join(" → ") };
}

function architecture(d) {
  const topo = state.topo || { tools: [], models: {} };
  const m = memStats();
  const { on: onList, live: liveList, agent } = turnParts();
  const on = new Set(onList), live = new Set(liveList);
  const chats = chatTurns();
  const gated = chats.filter((t) => t.gate != null), skip = gated.filter((t) => !t.gate).length;
  const n = (p) => (live.has(p) ? "on live" : on.has(p) ? "on" : "");
  const e = (cond, liveCond) => (liveCond ? "live" : cond ? "on" : "");
  const both = (a, b) => e(on.has(a) && on.has(b), (live.has(a) || live.has(b)) && on.has(a) && on.has(b));
  const box = (id, x, y, w, h, title, sub, go) => `<g class="node ${n(id)}" onclick="go('${go}')">
      <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="9"/><text class="nt" x="${x + 13}" y="${y + 24}">${esc(title)}</text>
      <text class="ns" x="${x + 13}" y="${y + 42}">${esc(sub)}</text></g>`;
  const usedTools = d ? [...new Set(d.spans.filter((s) => s.kind === "tool").map((s) => s.name))] : [];
  const toolSub = usedTools.length ? clip(usedTools.join(", "), 19) : `${topo.tools.length} MCP tools`;
  const ev = topo.evals;
  const ls = d && d.langsmith_url;
  const builds = d ? d.spans.filter((s) => s.kind === "harness" && s.harness === "context").length : 0;
  // memory boxes say whether this turn read from them (gold) or wrote to them (teal)
  const memUse = (p) => {
    const r = on.has(`read:${p}`), w = on.has(`write:${p}`);
    return r || w ? `${r ? `<tspan style="fill:var(--gold)">read</tspan>` : ""}${r && w ? " · " : ""}${w ? `<tspan style="fill:var(--teal)">wrote</tspan>` : ""}` : "idle this turn";
  };
  const memBox = (p, x, w, title, sub) => `${box(p, x, 452, w, 72, title, sub, `memory/${p}`).replace('class="node ', `class="node ${on.has(`write:${p}`) ? "wrote " : ""}`)}
    <text class="fl" x="${x + 13}" y="512" style="pointer-events:none">${memUse(p)}</text>`;

  return `<div class="diagram"><svg viewBox="0 -16 1044 680" role="img">
    <defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="head"/></marker></defs>
    <rect class="container" x="12" y="10" width="1020" height="638" rx="16"/>
    <text class="grp" x="16" y="-2">HARNESS — FastAPI app on :8000 · the turn inside is ephemeral</text>

    <path class="flow ${both("gateway", "wm")}" d="M160 100 L190 100" marker-end="url(#arr)"/>
    ${box("gateway", 32, 72, 128, 56, "Store page", "chat · cards", "graph")}
    ${box("wm", 192, 72, 144, 56, "Working memory", "full thread (state)", "graph")}
    <path class="flow ${both("wm", "ctx")}" d="M264 128 L264 157" marker-end="url(#arr)"/>
    ${box("ctx", 192, 160, 144, 56, "Context builder", builds ? `${builds} build${builds === 1 ? "" : "s"} this turn` : "before each LLM call", "harness")}
    <path class="flow ${e(on.has("ctx:orch"), live.has("ctx:orch"))}" d="M336 176 C358 176 360 112 381 112" marker-end="url(#arr)"/>
    <path class="flow ${e(on.has("ctx:agents"), live.has("ctx:agents"))}" d="M336 200 L381 200" marker-end="url(#arr)"/>

    <rect class="loopbox" x="370" y="56" width="168" height="276" rx="12"/>
    <text class="grp gold" x="384" y="48">LOOP · LANGGRAPH</text>
    ${box("orch", 384, 72, 140, 50, "Orchestrator", "plan → hand off", "graph")}
    <path class="flow ${both("orch", "agents")}" d="M454 122 L454 150" marker-end="url(#arr)"/><text class="fl" x="446" y="140" text-anchor="end">${!agent ? "1–3 steps" : agent.includes("→") ? `${agent.split("→").length} steps` : esc(agent)}</text>
    ${subAgents(chats, on, live, n)}
    ${box("tools", 384, 268, 140, 50, "Tools", toolSub, "tools")}
    <path class="flow ${both("agents", "orch")}" d="M494 150 L494 124" marker-end="url(#arr)"/><text class="fl" x="500" y="140">next</text>
    <path class="flow ${e(on.has("tools"), live.has("tools"))}" d="M454 248 L454 266" marker-start="url(#arr)" marker-end="url(#arr)"/>
    
    <path class="flow ${both("orch", "reply")}" d="M524 100 C540 100 540 108 556 108" marker-end="url(#arr)"/>
    ${box("reply", 558, 84, 104, 52, "Reply", "→ back to you", "graph")}
    <path class="flow ${e(on.has("reply"), live.has("reply"))}" d="M610 84 C610 40 596 34 566 34 L130 34 C104 34 96 44 96 72" marker-end="url(#arr)"/>
    <text class="fl mid" x="348" y="28">reply + cards, out the same page</text>
    <path class="flow dash sec ${e(on.has("save"), live.has("save"))}" d="M650 136 C660 150 660 200 660 590 C660 600 650 602 431 602" marker-end="url(#arr)"/>
    <text class="fl" x="668" y="242">end of turn:</text><text class="fl" x="668" y="254">chat log</text>

    <g class="node ${n("gate")}" onclick="go('memory/overview')"><path class="gate" d="M264 246 L364 296 L264 346 L164 296 Z"/></g>
    <text class="nt mid" x="264" y="287" style="pointer-events:none">Retrieval gate</text>
    <text class="ns mid" x="264" y="303" style="pointer-events:none">set by the planner</text>
    <text class="ns mid" x="264" y="317" style="pointer-events:none">${gated.length ? `${gated.length - skip} open · ${skip} closed` : "no turns yet"}</text>
    <path class="flow dash sec ${e(on.has("gate:retrieve"), live.has("gate:retrieve"))}" d="M264 246 L264 219" marker-end="url(#arr)"/><text class="fl" x="272" y="237">if open</text>
    <path class="flow dash sec ${e(on.has("read:procedural"), live.has("read:procedural"))}" d="M70 452 L70 196 L189 196" marker-end="url(#arr)"/>
    <text class="fl" x="78" y="236">always</text><text class="fl" x="78" y="249">(rules)</text>

    <text class="grp" x="40" y="404">MEMORY — three pillars</text>
    <rect class="memgroup" x="28" y="414" width="600" height="128" rx="12"/>
    <path class="flow dash sec ${e(on.has("read:semantic"), live.has("read:semantic"))}" d="M330 452 L273 346" marker-end="url(#arr)"/>
    <path class="flow dash sec ${e(on.has("read:episodic"), live.has("read:episodic"))}" d="M540 452 L304 331" marker-end="url(#arr)"/>
    ${memBox("procedural", 44, 208, "Procedural", `${m.playbooks} playbooks · ${m.skills} skills`)}
    ${memBox("semantic", 264, 204, "Semantic", `profile.json · ${m.facts} fact(s)`)}
    ${memBox("episodic", 480, 132, "Episodic", `${m.episodes} session(s)`)}

    ${box("consolidation", 44, 576, 384, 52, `Consolidation · every ${m.every} exchanges`, `${m.queued}/${m.every} queued → distilled into facts + summaries`, "memory/consolidation")}
    <path class="flow w sec ${e(on.has("consolidation"), live.has("consolidation"))}" d="M340 576 L340 527" marker-end="url(#arr)"/><text class="fl" x="350" y="560">distill</text>
    <path class="flow w sec ${e(on.has("consolidation"), live.has("consolidation"))}" d="M420 576 C430 556 520 556 530 527" marker-end="url(#arr)"/>

    <rect class="container ops" x="736" y="40" width="280" height="190" rx="14"/>
    <text class="grp gold" x="752" y="64">LLM OPS — watch, judge</text>
    <path class="flow ${e(on.has("trace"), live.has("trace"))}" d="M662 104 C700 100 726 100 752 104" marker-end="url(#arr)"/>
    <text class="fl" x="680" y="94">each turn</text>
    ${box("trace", 752, 80, 250, 46, "Trace", `every turn · ${state.traces.length} saved as json`, "graph")}
    <g class="node" ${ls ? `onclick="window.open('${esc(ls)}','_blank')"` : ""}><rect x="752" y="132" width="250" height="40" rx="9"/>
      <text class="nt" x="765" y="157">LangSmith</text><text class="ns ${ls ? "link" : ""}" x="850" y="157">${ls ? "this turn ↗" : topo.langsmith_project ? "on" : "off"}</text></g>
    <g class="node"><rect x="752" y="178" width="250" height="40" rx="9"/>
      <text class="nt" x="765" y="203">Evals</text><text class="ns" x="815" y="203">${ev ? `${ev.passed}/${ev.cases} passed · ${esc(String(ev.run_at).slice(0, 10))}` : "15 cases · evals/run.py"}</text></g>

    <path class="flow ${e(on.has("mcp"), live.has("mcp"))}" d="M524 293 L600 293 C640 293 650 300 700 300" marker-end="url(#arr)"/>
    <text class="fl" x="548" y="284">tools/call</text><text class="fl" x="548" y="312">JSON-RPC</text>
    ${mcpZone(topo, on, live)}
    ${llmBox(topo, d, on, live)}
  </svg></div>
  <div class="legend"><span style="color:var(--gold)">gold = used / read by this turn · pulse = working now</span><span style="color:var(--teal)">teal box = written this turn</span><span>dashed = memory paths, faded until used</span><span>resets when the next turn starts</span></div>`;
}

// The specialists the orchestrator hands off to: all four listed, the one this turn used lit, with how often each was picked.
function subAgents(chats, on, live, n) {
  const X = 384, Y = 150, W = 140, H = 96;
  const lines = AGENTS.map((a, i) => {
    const y = Y + 44 + i * 15, k = `agent:${a}`, used = on.has(k);
    const c = live.has(k) ? "on live" : used ? "on" : "";
    const count = chats.filter((t) => planOf(t).includes(a)).length;
    return `<g class="tl ${c}"><rect x="${X + 5}" y="${y - 11}" width="${W - 10}" height="14" rx="3"/>
      <text class="ns" x="${X + 13}" y="${y}">${used ? "● " : "○ "}${esc(a)}</text><text class="ns" x="${X + W - 12}" y="${y}" text-anchor="end">${count}</text></g>`;
  }).join("");
  return `<g class="node ${n("agents")}" onclick="go('graph')"><rect x="${X}" y="${Y}" width="${W}" height="${H}" rx="9"/>
    <text class="nt" x="${X + 13}" y="${Y + 22}">Sub-agents</text><text class="fl" x="${X + W - 12}" y="${Y + 22}" text-anchor="end">ReAct</text></g>${lines}`;
}

// The commerce MCP server: every tool (gold = called this turn), and a note on the MCP Apps cards it serves.
function mcpZone(topo, on, live) {
  const tools = topo.tools.filter((t) => AGENTS.some((a) => (topo.agents[a] || []).includes(t)));
  const half = Math.ceil(tools.length / 2);
  const cards = [...new Set(Object.values(topo.ui_tools || {}))];
  const X = 700, Y = 262, W = 316, rowsH = half * 17;
  const H = 58 + rowsH + 64;
  const line = (t, i) => {
    const x = X + 12 + (i >= half ? 152 : 0), y = Y + 50 + (i % half) * 17, k = `tool:${t}`;
    const c = live.has(k) ? "on live" : on.has(k) ? "on" : "";
    return `<g class="tl ${c}"><rect x="${x - 5}" y="${y - 12}" width="148" height="16" rx="3"/><text class="ns" x="${x}" y="${y}">${esc(t)}${topo.ui_tools[t] ? " ▣" : ""}</text></g>`;
  };
  const apps = live.has("apps") ? "on live" : on.has("apps") ? "on" : "";
  return `<g class="node ${live.has("mcp") ? "on live" : on.has("mcp") ? "on" : ""}" onclick="go('tools')">
      <rect x="${X}" y="${Y}" width="${W}" height="${H}" rx="12" style="stroke:rgba(127,214,198,.5)"/></g>
    <text class="grp" x="${X + 14}" y="${Y + 22}" style="fill:var(--teal)">COMMERCE MCP SERVER · ${tools.length} TOOLS</text>
    ${tools.map(line).join("")}
    <g class="tl ${apps}"><rect x="${X + 7}" y="${Y + 58 + rowsH - 2}" width="${W - 14}" height="54" rx="5"/>
      <text class="ns" x="${X + 14}" y="${Y + 72 + rowsH}">▣ MCP Apps: ${cards.length} ui:// cards show results</text>
      <text class="fl" x="${X + 14}" y="${Y + 88 + rowsH}">${esc(cards.map((c) => c.replace(".html", "").replace("_", " ")).join(" · "))}</text>
      <text class="fl" x="${X + 14}" y="${Y + 102 + rowsH}">card buttons call tools directly, no LLM</text></g>`;
}

// The model, outside the app: what this turn spent on it.
function llmBox(topo, d, on, live) {
  const X = 700, Y = 560, W = 316, H = 76;
  const provider = topo.provider === "anthropic" ? "Anthropic API" : topo.provider === "openai" ? "OpenAI API" : "subAPI :8787 → Claude";
  const turn = d && d.llm_calls ? `this turn: ${d.llm_calls} calls · ${kfmt(d.tokens)} tokens · ${ms(d.llm_ms)}` : "this turn: no LLM call";
  return `<g class="node ${live.has("llmx") ? "on live" : on.has("llmx") ? "on" : ""}"><rect x="${X}" y="${Y}" width="${W}" height="${H}" rx="9" style="stroke-dasharray:5 4"/>
      <text class="nt" x="${X + 13}" y="${Y + 22}">LLM · outside the app</text><text class="fl" x="${X + W - 13}" y="${Y + 22}" text-anchor="end">${esc(provider)}</text>
      <text class="ns" x="${X + 13}" y="${Y + 42}">planner + gate ${esc(topo.models.router || "")} · agents ${esc(topo.models.agents || "")}</text>
      <text class="ns" x="${X + 13}" y="${Y + 60}">${esc(turn)}</text></g>`;
}

function latestTurn(t) {
  const plan = planOf(t);
  const route = t.kind === "card" ? "card button · no LLM" : plan.length ? plan.map((a) => AGENT_NAME[a] || a).join(" → ") : "planning…";
  const mem = PILLARS.filter((p) => memSpans(t, p, "read").some((s) => s.used));
  return `<div class="latest">
    <div class="q">${esc(t.message)}</div>
    <div class="chips"><span class="pill gold">${esc(route)}</span>
      ${t.gate != null ? `<span class="pill ${t.gate ? "gold" : "dim"}">gate · ${t.gate ? "retrieve" : "skip"}${mem.length ? ": " + mem.join(", ") : ""}</span>` : ""}
      ${[...new Set(t.tools)].map((x) => `<span class="pill">${esc(x)}</span>`).join("")}
      ${t.status === "running" ? `<span class="pill gold">running</span>` : t.status === "error" ? `<span class="pill red">error</span>` : ""}</div>
    <div class="r">${esc(t.reply || (t.status === "running" ? "Working on it…" : ""))}</div>
    <div class="m">${clock(t.started)} · ${ms(t.duration_ms)} · ${t.llm_calls} LLM · ${t.tools.length} tools · ${kfmt(t.tokens)} tokens${t.cost ? ` · ~$${t.cost.toFixed(4)}` : ""} ·
      <a href="#${t.id}">step by step</a>${t.langsmith_url ? ` · <a href="${esc(t.langsmith_url)}" target="_blank" rel="noopener">LangSmith ↗</a>` : ""}</div>
  </div>`;
}

// ---------------- graph: one turn, step by step ----------------

function focusTrace() {
  const live = state.traces.find((t) => t.status === "running" && t.kind === "chat");
  if (!state.focusId && live) return live;
  const id = state.focusId || (chatTurns()[0] || {}).id;
  return state.traces.find((t) => t.id === id);
}

window.focusTurn = (id) => { state.focusId = id || null; stopReplay(); state.replay.step = -1; poll(); };
function stopReplay() { clearInterval(state.replay.timer); state.replay.playing = false; }
window.replay = (cmd, i) => {
  const f = focusTrace();
  const n = replaySteps(f && state.details.get(f.id)).length;
  const r = state.replay;
  if (cmd === "play") {
    stopReplay();
    r.step = r.step < 0 || r.step >= n - 1 ? 0 : r.step;
    r.playing = true;
    r.timer = setInterval(() => { if (r.step >= n - 1) stopReplay(); else r.step++; render(true); }, 1100);
  } else if (cmd === "pause") stopReplay();
  else if (cmd === "prev") { stopReplay(); r.step = Math.max(0, (r.step < 0 ? n : r.step) - 1); }
  else if (cmd === "next") { stopReplay(); r.step = Math.min(n - 1, r.step + 1); }
  else if (cmd === "go") { stopReplay(); r.step = i; }
  else if (cmd === "all") { stopReplay(); r.step = -1; }
  render(true);
};
document.addEventListener("keydown", (e) => {
  if (state.view !== "graph" || e.target.tagName === "SELECT") return;
  if (e.key === "ArrowRight") replay("next");
  if (e.key === "ArrowLeft") replay("prev");
  if (e.key === " ") { e.preventDefault(); replay(state.replay.playing ? "pause" : "play"); }
});

// One trace → the steps a person would narrate. Each step names the graph nodes and edges it lights.
function replaySteps(d) {
  if (!d) return [];
  const by = Object.fromEntries(d.spans.map((s) => [s.id, s]));
  const owner = (s) => { let c = by[s.parent]; while (c) { if (c.kind === "agent") return c.agent; if (c.kind === "orchestrator") return "router"; c = by[c.parent]; } return null; };
  const used = new Set(planOf(d));
  const t0 = d.started, steps = [];
  for (const s of [...d.spans].sort((a, b) => a.start - b.start)) {
    const base = { id: s.id, at: s.start - t0, took: s.end ? s.end - s.start : null, status: s.status, kind: s.kind };
    if (s.kind === "request") {
      steps.push({ ...base, took: null, nodes: ["start"], edges: [], title: "Shopper message arrives", detail: d.message });
    } else if (s.kind === "orchestrator") {
      const l = d.spans.find((x) => x.parent === s.id && x.kind === "llm");
      steps.push({ ...base, kind: "router", nodes: ["router"], edges: ["start>router"], tokens: l && l.tokens, cost: l && l.cost,
        title: `Planner makes the plan → ${s.routed_to || "…"}`, detail: l ? clip(l.output, 300) : "" });
    } else if (s.kind === "llm" && owner(s) === "router") {
      continue; // part of the router step
    } else if (s.kind === "harness" && s.harness === "memory") {
      const p = s.memory, mem = { ...base, kind: "memory", detail: clip(s.output, 500), title: s.name };
      if (p === "gate") steps.push({ ...mem, nodes: ["gate"], edges: ["router>gate"] });
      else if (p === "episodic" && s.op === "write") steps.push({ ...mem, nodes: s.used ? ["save"] : [], edges: s.used ? ["end>save"] : [] });
      else if (p === "consolidation") steps.push({ ...mem, nodes: s.used ? ["save", "consolidation"] : ["save"], edges: s.used ? ["end>save", "save>consolidation"] : ["end>save"] });
      else if (PILLARS.includes(p)) steps.push({ ...mem, sub: true, nodes: s.used ? [`mem:${p}`] : [], edges: s.used && s.op === "read" ? [`gate>mem:${p}`] : [] });
      else steps.push({ ...mem, sub: true, nodes: [], edges: [] });
    } else if (s.kind === "harness") {
      // the other harness parts: show what stepped in (anything but a quiet pass) and every confirmation
      if (s.outcome === "pass" && s.harness !== "guardrail" && !s.name.startsWith("Handoff")) continue;
      steps.push({ ...base, kind: "harness", sub: true, nodes: [], edges: [], title: `${s.label || s.harness} · ${s.name}`, detail: clip(s.output, 400) });
    } else if (s.kind === "agent") {
      steps.push({ ...base, nodes: [s.agent], edges: [`gate>${s.agent}`], title: `${AGENT_NAME[s.agent] || s.name} agent takes over`, detail: "" });
    } else if (s.kind === "llm") {
      const a = owner(s), calls = s.tool_calls || [];
      steps.push({ ...base, nodes: [a], edges: [], tokens: s.tokens, cost: s.cost,
        title: calls.length ? `${AGENT_NAME[a] || a} thinks → calls ${calls.map((c) => c.name).join(", ")}` : `${AGENT_NAME[a] || a} thinks → writes the answer`,
        detail: calls.length ? calls.map((c) => `${c.name}(${clip(c.args, 160)})`).join("\n") : clip(s.output, 300) });
    } else if (s.kind === "tool") {
      const a = owner(s);
      steps.push({ ...base, nodes: [a, `tool:${a}:${s.name}`], edges: [`${a}>tools`], title: `Tool · ${s.name}`,
        detail: `arguments ${clip(s.input, 160)}\nresult    ${clip(s.output, 260)}` });
    } else if (s.kind === "ui" && s.name.startsWith("Card button")) {
      steps.push({ ...base, nodes: [], edges: [], title: `Shopper clicks a card button → ${s.tool} (no LLM)`, detail: clip(s.output, 260) });
    } else if (s.kind === "ui" && s.name.startsWith("MCP App rendered")) {
      steps.push({ ...base, nodes: [], edges: [], title: `Card shown · ${s.name.split("· ")[1] || ""}`, detail: "" });
    }
  }
  if (d.status !== "running") {
    steps.push({ id: "end", kind: "end", at: (d.ended || Date.now()) - t0, took: null, status: d.status, nodes: ["end"],
      edges: [...used].map((a) => `${a}>end`), title: d.status === "ok" ? "Reply goes back to the shopper" : "Turn ended with an error",
      detail: clip(d.reply || d.error, 400) });
  }
  return steps.sort((a, b) => a.at - b.at);
}

function graph(status) {
  const topo = state.topo;
  if (!topo) return `<h1 class="title">Graph</h1>${status}<div class="empty">Loading…</div>`;
  const focus = focusTrace();
  const d = focus && state.details.get(focus.id);
  const steps = replaySteps(d);
  const isLive = focus && focus.status === "running";
  const r = state.replay;
  const cur = r.step >= 0 && steps.length ? Math.min(r.step, steps.length - 1) : isLive ? steps.length - 1 : -1;
  const shown = cur >= 0 ? steps.slice(0, cur + 1) : steps;
  const now = cur >= 0 ? steps[cur] : null;
  const onN = new Set(shown.flatMap((s) => s.nodes)), onE = new Set(shown.flatMap((s) => s.edges));
  const liveN = new Set(now ? now.nodes : []), liveE = new Set(now ? now.edges : []);
  const n = (k) => (liveN.has(k) ? "on live" : onN.has(k) ? "on" : "");
  const e = (k) => (liveE.has(k) ? "live" : onE.has(k) ? "on" : "");

  // layout: START → Router → Gate → one row per agent → its tools → END; memory hangs under the gate
  const rows = AGENTS.map((a) => ({ a, tools: topo.agents[a] || [] }));
  let y = 40;
  for (const row of rows) { row.h = Math.max(56, 30 + row.tools.length * 17); row.y = y + row.h / 2; y += row.h + 14; }
  const H = y + 10, cy = (rows[0].y + rows[rows.length - 1].y) / 2;
  const curve = (x1, y1, x2, y2) => { const mx = (x1 + x2) / 2; return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`; };
  const text = (x, yy, s, c = "") => `<text class="${c}" x="${x}" y="${yy}">${esc(s)}</text>`;
  const box = (k, x, yc, w, h, title, sub, rx = 9) => `<g class="node ${n(k)}"><rect x="${x}" y="${yc - h / 2}" width="${w}" height="${h}" rx="${rx}"/>
    ${text(x + 12, sub ? yc - 3 : yc + 4, title, "nt")}${sub ? text(x + 12, yc + 14, sub, "ns") : ""}</g>`;
  const A = { x: 410, w: 170 }, T = { x: 630, w: 230 }, END = { x: 916, w: 92 };
  const G = { x: 330, y: cy };
  // memory sits in the empty space under Router/Gate; the write path (save → consolidation) under END
  const memY = cy + 118, MH = 60, PW = 110, px = (i) => 14 + i * (PW + 8);
  const W2 = { x: 892, w: 122 }, saveY = cy + 96, conY = cy + 176, VH = Math.max(H, conY + 40) + 26;
  const llmSteps = {};
  for (const s of shown) if (s.kind === "llm") llmSteps[s.nodes[0]] = (llmSteps[s.nodes[0]] || 0) + 1;

  let svg = "";
  svg += `<path class="flow ${e("start>router")}" d="M84,${cy} L112,${cy}"/>`;
  svg += `<path class="flow ${e("router>gate")}" d="M252,${cy} L290,${cy}"/>`;
  for (const { a, y: ry, tools } of rows) {
    svg += `<path class="flow dash ${e(`gate>${a}`)}" d="${curve(370, cy, A.x, ry)}"/>`;
    if (tools.length) svg += `<path class="flow ${e(`${a}>tools`)}" d="M${A.x + A.w},${ry} L${T.x},${ry}"/>`;
    // every row reaches END from the tools column's right edge, so no line crosses a box
    const from = tools.length ? T.x + T.w : A.x + A.w;
    svg += `<path class="flow ${e(`${a}>end`)}" d="M${from},${ry} L${T.x + T.w},${ry} ${curve(T.x + T.w, ry, END.x, cy).replace("M", "L")}"/>`;
  }
  PILLARS.forEach((p, i) => { svg += `<path class="flow dash ${e(`gate>mem:${p}`)}" d="M${G.x},${cy + 40} L${px(i) + PW / 2},${memY}"/>`; });
  svg += `<path class="flow ${e("end>save")}" d="M${END.x + END.w / 2},${cy + 16} L${END.x + END.w / 2},${saveY - 26}" marker-end="url(#garr)"/>`;
  svg += `<path class="flow ${e("save>consolidation")}" d="M${END.x + END.w / 2},${saveY + 26} L${END.x + END.w / 2},${conY - 26}" marker-end="url(#garr)"/>`;
  svg += `<path class="flow dash ${e("consolidation>mem")}" d="M${W2.x + W2.w / 2},${conY + 26} L${W2.x + W2.w / 2},${VH - 12} L${px(1) + PW / 2},${VH - 12} L${px(1) + PW / 2},${memY + MH + 2}" marker-end="url(#garr)"/>`;
  svg += text(px(1) + PW / 2 + 10, VH - 18, "distill → facts + episode", "fl");

  svg += box("start", 14, cy, 70, 32, "START", "", 16);
  svg += box("router", 112, cy, 140, 52, "Planner", topo.models.router);
  svg += `<g class="node ${n("gate")}"><path class="gate" d="M${G.x} ${cy - 40} L${G.x + 40} ${cy} L${G.x} ${cy + 40} L${G.x - 40} ${cy} Z"/></g>`
    + text(G.x, cy - 2, "Gate", "nt mid") + text(G.x, cy + 13, "memory?", "ns mid");
  for (const { a, y: ry, h, tools } of rows) {
    const l = llmSteps[a];
    svg += box(a, A.x, ry, A.w, 50, AGENT_NAME[a], l ? `↻ ${l} LLM step${l > 1 ? "s" : ""}` : tools.length ? "LLM ⇄ tools" : "one LLM call");
    if (!tools.length) continue;
    const anyOn = tools.some((t) => onN.has(`tool:${a}:${t}`));
    svg += `<g class="node ${anyOn ? "on" : ""}" onclick="go('tools')"><rect x="${T.x}" y="${ry - h / 2}" width="${T.w}" height="${h}" rx="9"/></g>`;
    tools.forEach((t, i) => {
      const k = `tool:${a}:${t}`, ty = ry - h / 2 + 22 + i * 17;
      svg += `<g class="tl ${liveN.has(k) ? "on live" : onN.has(k) ? "on" : ""}"><rect x="${T.x + 5}" y="${ty - 12}" width="${T.w - 10}" height="16" rx="3"/>${text(T.x + 12, ty, t, "ns")}</g>`;
    });
  }
  svg += box("end", END.x, cy, END.w, 32, "END", "", 16);
  // memory, under the gate
  svg += `<text class="grp" x="14" y="${memY - 10}">MEMORY</text>`;
  PILLARS.forEach((p, i) => {
    const x = px(i);
    const reads = memSpans(d, p, "read"), hit = reads.some((s) => s.used);
    svg += `<g class="node ${n(`mem:${p}`)}" onclick="go('memory/${p}')"><rect x="${x}" y="${memY}" width="${PW}" height="${MH}" rx="9"/>
      ${text(x + 11, memY + 24, p[0].toUpperCase() + p.slice(1), "nt")}${text(x + 11, memY + 43, hit ? "used" : reads.length ? "nothing used" : "not read", "ns")}</g>`;
  });
  svg += `<g onclick="go('memory/consolidation')">${box("save", W2.x, saveY, W2.w, 52, "Save", "→ chat_log")}${box("consolidation", W2.x, conY, W2.w, 52, "Consolidate", `every ${memStats().every} turns`)}</g>`;
  svg = `<defs><marker id="garr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10 z" class="head"/></marker></defs>` + svg;

  const picker = `<select onchange="focusTurn(this.value)">
      <option value="" ${state.focusId ? "" : "selected"}>${isLive && !state.focusId ? "Live turn (following)" : "Latest turn"}</option>
      ${chatTurns().slice(0, 25).map((t) => `<option value="${t.id}" ${state.focusId === t.id ? "selected" : ""}>${clock(t.started)} · ${esc(clip(t.message, 60))}</option>`).join("")}
    </select>`;
  const controls = `<div class="rbar">${picker}
      <button onclick="replay('${r.playing ? "pause" : "play"}')">${r.playing ? "❚❚ Pause" : "▶ Replay"}</button>
      <button onclick="replay('prev')" title="previous step (←)">◀</button><button onclick="replay('next')" title="next step (→)">▶</button>
      <button onclick="replay('all')" ${cur < 0 ? "disabled" : ""}>Whole turn</button>
      <span class="sub">${steps.length ? (cur >= 0 ? `step ${cur + 1} of ${steps.length}` : `${steps.length} steps`) : ""}${isLive ? " · live" : ""}</span></div>`;

  const total = d ? Math.max((d.ended || Date.now()) - d.started, 1) : 1;
  const strip = steps.length ? `<div class="strip">${steps.map((s, i) => `
      <div class="step ${i === cur ? "on" : ""} ${cur >= 0 && i > cur ? "later" : ""} ${s.sub ? "sub" : ""} k-${s.kind}" onclick="replay('go', ${i})">
        <span class="n">${i + 1}</span><span class="at">+${ms(s.at)}</span>
        <span class="tt">${esc(s.title)}${s.status === "error" ? ` <span class="pill red">error</span>` : ""}</span>
        <span class="tk">${s.tokens && s.tokens.total ? kfmt(s.tokens.total) + " tok" + (s.cost ? ` · $${s.cost.toFixed(4)}` : "") : ""}</span>
        <span class="du">${s.took != null ? ms(s.took) : ""}</span>
        <span class="tl2"><i style="left:${(s.at / total) * 100}%;width:${Math.max(((s.took || 0) / total) * 100, 0.8)}%"></i></span>
      </div>${i === cur && s.detail ? `<pre class="sdetail">${esc(s.detail)}</pre>` : ""}`).join("")}</div>`
    : `<div class="empty">No turn yet. Ask something in the <a href="/" target="_blank">store</a>.</div>`;

  return `
    <h1 class="title">Graph</h1>${status}
    ${controls}
    ${focus ? `<div class="q-now">“${esc(focus.message)}”</div>` : ""}
    <div class="diagram"><svg viewBox="0 0 1024 ${VH}" style="min-width:820px">${svg}</svg></div>
    <div class="legend"><span style="color:var(--gold)">gold = used in this turn · pulse = this step</span><span>← → or space to step</span></div>
    <h4 class="section">Steps${d ? ` · ${ms(d.duration_ms)} · ${d.llm_calls} LLM · ${d.tools.length} tools · ${kfmt(d.tokens)} tokens${d.cost ? ` · ~$${d.cost.toFixed(4)}` : ""}` : ""}${d && d.langsmith_url ? ` · <a href="${esc(d.langsmith_url)}" target="_blank" rel="noopener" style="color:var(--gold)">LangSmith ↗</a>` : ""}</h4>
    ${strip}`;
}

// ---------------- memory ----------------

window.consolidateNow = async (btn) => {
  btn.disabled = true; btn.textContent = "Consolidating…";
  try { const r = await fetch("/api/memory/consolidate", { method: "POST" }); if (!r.ok) alert((await r.json()).detail); }
  finally { state.sig = null; poll(); }  // redraw even if nothing changed, so the button never stays stuck
};

const CLEAR_WHAT = {
  semantic: "every saved fact (profile.json)",
  episodic: "every past-session summary (episodes.json)",
  consolidation: "the chat log, queued and already consolidated (chat_log.json)",
  all: "all of this shopper's semantic and episodic memory and the chat log",
};

window.clearMemory = async (kind, btn) => {
  const user = state.mem ? state.mem.user : "";
  if (!confirm(`Delete ${CLEAR_WHAT[kind]} for ${user}? This can't be undone.`)) return;
  btn.disabled = true; btn.textContent = "Clearing…";
  try {
    const r = await fetch(`/api/memory/${kind}?user=${encodeURIComponent(user)}`, { method: "DELETE" });
    if (!r.ok) alert(`Could not clear: ${(await r.json().catch(() => ({}))).detail || r.status}`);
  } finally { state.sig = null; poll(); }  // redraw even if nothing changed, so the button never stays stuck
};

const clearBtn = (kind, count, label) =>
  `<div class="rbar"><button class="btn danger" onclick="clearMemory('${kind}', this)" ${count ? "" : "disabled"}>${label}</button></div>`;

function memoryView(status) {
  const mem = state.mem;
  if (!mem) return `<h1 class="title">Memory</h1>${status}<div class="empty">Loading…</div>`;
  const m = memStats();
  const tab = ["overview", "semantic", "episodic", "procedural", "consolidation"].includes(state.tab) ? state.tab : "overview";
  const tabs = `<div class="tabs">${[["overview", "Overview", ""], ["semantic", "Semantic", m.facts], ["episodic", "Episodic", m.episodes],
    ["procedural", "Procedural", m.skills + m.playbooks], ["consolidation", "Consolidation", m.queued]]
    .map(([k, l, c]) => `<a href="#memory/${k}" class="${k === tab ? "on" : ""}">${l}${c !== "" ? `<span>${c}</span>` : ""}</a>`).join("")}</div>`;
  const body = { overview: memOverview, semantic: memSemantic, episodic: memEpisodic, procedural: memProcedural, consolidation: memConsolidation }[tab](mem);
  return `<h1 class="title">Memory <small>— ${esc(mem.user)}</small></h1>${status}${tabs}${body}`;
}

function memOverview(mem) {
  const m = memStats();
  const gated = chatTurns().filter((t) => t.gate != null), retrieve = gated.filter((t) => t.gate).length;
  const pct = gated.length ? Math.round((retrieve / gated.length) * 100) : 0;
  return `
    <div class="howto"><b>Plain files, no database.</b> Everything lives under <code>${esc(mem.dir.split("/").slice(-1)[0])}/${esc(mem.user)}/</code>: <code>profile.json</code> (semantic), <code>episodes.json</code> (episodic), <code>chat_log.json</code> (waiting for consolidation). Procedural memory is <code>prompts/playbooks.json</code> plus <code>skills/*/SKILL.md</code>.</div>
    ${clearBtn("all", m.facts + m.episodes + (mem.logged || 0), "Clear all shopper memory")}
    <h4 class="section" style="margin-top:0">The three pillars</h4>
    <div class="pillars">
      <a class="card" href="#memory/semantic"><span class="label">Semantic</span><div class="big">${m.facts}</div><div class="s">lasting facts about the shopper: budget, recipient, likes. Written only from their own words, through a guard</div></a>
      <a class="card" href="#memory/episodic"><span class="label">Episodic</span><div class="big">${m.episodes}</div><div class="s">one summary per session: asked, products seen, added, outcome, plus the consolidated summary</div></a>
      <a class="card" href="#memory/procedural"><span class="label">Procedural</span><div class="big">${m.skills + m.playbooks}</div><div class="s">${m.playbooks} playbooks + ${m.skills} SKILL.md skills, matched to the agent and the task</div></a>
    </div>
    <h4 class="section">Retrieval gate — does this turn even need memory?</h4>
    <div class="split"><div><span class="label">Skip</span><b>${gated.length ? 100 - pct : 0}%</b></div>
      <div><span class="label">Retrieve</span><b style="color:var(--gold)">${pct}%</b></div><span class="of">of ${gated.length} turns</span></div>
    <div class="splitbar"><i style="width:${pct}%"></i></div>
    <div class="note">The planner answers it in the same call that makes the plan (<code>{"steps": …, "memory": true}</code>), so the gate costs no extra call. A message about the past ("last time", "again") always opens it.</div>`;
}

function memSemantic(mem) {
  const facts = Object.entries(mem.facts);
  return `<p class="lead">What is true about the shopper now. The planner extracts facts each turn and consolidation distills more from the chat log; both go through the write guard (known keys, the shopper's own words, no personal or payment data). Read when the gate retrieves.</p>
    ${clearBtn("semantic", facts.length, "Clear semantic memory")}
    ${facts.length ? `<div class="list">${facts.map(([k, f]) => `<div class="row"><div><span class="nm">${esc(k)}</span> ${esc(Array.isArray(f.value) ? f.value.join(", ") : f.value)}
      <div class="sub2">${f.session === "consolidation" ? "from consolidation" : `session ${esc(String(f.session).slice(0, 8))}`}</div></div><span class="when">${esc(f.said)}</span></div>`).join("")}</div>`
      : `<div class="empty">No facts yet. Tell the store something lasting, like "my budget is usually under $50".</div>`}`;
}

function memEpisodic(mem) {
  return `<p class="lead">What happened in past sessions, one entry per chat, written at the end of every turn. Recalled when the gate retrieves and a past session shares words with the message, or always when the shopper refers to the past.</p>
    ${clearBtn("episodic", mem.episodes.length, "Clear episodic memory")}
    ${mem.episodes.length ? `<div class="list">${mem.episodes.map((e) => `<div class="row"><div>${esc(e.summary || e.asked.join(" · "))}
      <div class="sub2">${esc(e.outcome)} · ${Object.keys(e.products).length} products seen${e.agents.length ? " · " + e.agents.join(", ") : ""}${e.summary ? " · consolidated" : ""}</div></div><span class="when">${esc(e.updated || e.started)}</span></div>`).join("")}</div>`
      : `<div class="empty">No sessions yet.</div>`}`;
}

function memProcedural(mem) {
  const item = (s) => `<div class="row skill" style="grid-template-columns:1fr">
      <div><span class="nm">${esc(s.id)}</span> <span class="pill ${s.kind === "skill" ? "gold" : "dim"}">${s.kind}</span> <span class="sub2">· ${esc(s.description || (s.agents || []).join(", "))}</span>
      <div class="chips" style="margin:8px 0 0">${s.always ? `<span class="pill dim">always</span>` : (s.when || []).map((t) => `<span class="pill dim">${esc(t)}</span>`).join("")}</div>
      <pre>${esc(s.steps.map((x, i) => `${i + 1}. ${x}`).join("\n"))}</pre><div class="sub2">${esc(s.source)}</div></div></div>`;
  const skills = mem.procedural.filter((p) => p.kind === "skill"), books = mem.procedural.filter((p) => p.kind !== "skill");
  return `<p class="lead">How to act. Before each specialist's LLM call the context builder ranks these by agent and trigger words and puts the best ones in <code>&lt;playbook&gt;</code>. Not gated: rules apply whatever the gate decides. Add a skill by dropping a folder with a <code>SKILL.md</code> into <code>skills/</code>. Not cleared from here: these are files in the repo, edit them instead.</p>
    <h4 class="section" style="margin-top:0">Skills · skills/*/SKILL.md</h4><div class="list">${skills.map(item).join("") || `<div class="empty">No skills.</div>`}</div>
    <h4 class="section">Playbooks · prompts/playbooks.json</h4><div class="list">${books.map(item).join("")}</div>`;
}

function memConsolidation(mem) {
  const m = memStats();
  const runs = state.traces.filter((t) => t.kind === "consolidation");
  const running = mem.consolidating || runs.some((t) => t.status === "running");
  return `
    <div class="howto"><b>How it works.</b> Every exchange (shopper message + reply) is appended to <code>chat_log.json</code>. Every ${m.every} exchanges a cheap model (${esc((state.topo && state.topo.models.router) || "planner model")}) reads the unconsolidated log and distills it into <b>facts</b> (semantic, through the same write guard) and a <b>summary</b> on each session's episode (episodic). It runs in the background with its own trace, so the shopper never waits for it.</div>
    <div class="stats4">
      <div class="card"><span class="label">Exchanges queued</span><div class="big">${m.queued}</div></div>
      <div class="card"><span class="label">Trigger</span><div class="big">${m.every}</div></div>
      <div class="card"><span class="label">Facts total</span><div class="big">${m.facts}</div></div>
      <div class="card"><span class="label">Sessions total</span><div class="big">${m.episodes}</div></div>
    </div>
    <div class="rbar" style="margin-top:12px"><button class="btn" onclick="consolidateNow(this)" ${m.queued && !running ? "" : "disabled"}>${running ? "Consolidating…" : "Consolidate now"}</button>
      <button class="btn danger" onclick="clearMemory('consolidation', this)" ${mem.logged && !running ? "" : "disabled"}>Clear chat log</button>
      <span class="sub">${m.queued ? `${m.every - m.queued > 0 ? `${m.every - m.queued} more exchange(s) until it runs by itself` : "runs after the next turn"}` : "nothing queued"}</span></div>
    <h4 class="section">Queued exchanges</h4>
    ${mem.pending.length ? `<div class="list">${mem.pending.map((p) => `<div class="row"><div><span class="nm" style="color:var(--gold)">shopper</span> ${esc(clip(p.shopper, 200))}
      <div class="sub2">assistant: ${esc(clip(p.assistant, 200))}</div></div><span class="when">${esc(p.at)}</span></div>`).join("")}</div>` : `<div class="empty">Nothing queued.</div>`}
    <h4 class="section">Runs</h4>
    ${runs.length ? `<div class="list">${runs.map((t) => `<div class="row"><div>${esc(t.message)} <span class="pill ${t.status === "ok" ? "green" : t.status === "error" ? "red" : "gold"}">${t.status}</span>
      <div class="sub2">${ms(t.duration_ms)} · ${kfmt(t.tokens)} tokens${t.reply ? " · " + esc(clip(t.reply, 160)) : ""}</div></div><span class="when">${clock(t.started)}</span></div>`).join("")}</div>` : `<div class="empty">No runs since the server started.</div>`}`;
}

// ---------------- tools ----------------

function toolsView(status) {
  const topo = state.topo;
  if (!topo) return `<h1 class="title">Tools</h1>${status}<div class="empty">Loading…</div>`;
  const calls = state.traces.flatMap((t) => t.tool_calls.map((c) => ({ ...c, turn: t })));
  const count = (name) => calls.filter((c) => c.tool === name).length;
  const users = (name) => AGENTS.filter((a) => (topo.agents[a] || []).includes(name));
  const tools = topo.tools.filter((t) => users(t).length);
  // which agent called each tool: the nearest agent span above it
  const by = (t) => { const d = state.details.get(t.id); if (!d) return {}; const m = Object.fromEntries(d.spans.map((x) => [x.id, x]));
    return Object.fromEntries(d.spans.filter((x) => x.kind === "tool").map((x) => { let c = m[x.parent]; while (c && c.kind !== "agent") c = m[c.parent]; return [x.id, c && c.agent]; })); };
  const recent = state.traces.filter((t) => t.kind !== "consolidation").flatMap((t) => {
    const d = state.details.get(t.id);
    return d ? d.spans.filter((s) => s.kind === "tool").map((s) => ({ s, t })) : t.tool_calls.map((c) => ({ s: { name: c.tool, status: c.status, start: t.started }, t }));
  }).slice(0, 30);
  return `
    <h1 class="title">Tools</h1>${status}
    <p class="lead">What the agents can do. Every tool lives on the commerce MCP server (<code>/mcp</code>); each agent only gets the ones it needs.</p>
    <div class="list">${tools.map((t) => `<div class="row"><div><span class="nm">${esc(t)}</span> <span class="sub2">· ${users(t).map((a) => AGENT_NAME[a]).join(", ")}</span>
      <div class="sub2">${esc(clip((topo.tool_info || {})[t] || "", 220))}</div></div><span class="when">${count(t)} call${count(t) === 1 ? "" : "s"}</span></div>`).join("")}</div>
    <h4 class="section">Recent calls</h4>
    ${recent.length ? `<table class="calls"><thead><tr><th>Time</th><th>Tool</th><th>From</th><th>Arguments</th><th></th></tr></thead><tbody>
      ${recent.map(({ s, t }) => `<tr><td>${clock(s.start)}</td><td>${esc(s.name)}</td><td>${t.kind === "card" ? "card button" : esc(AGENT_NAME[(by(t)[s.id]) || ""] || planOf(t).map((a) => AGENT_NAME[a]).join(", "))}</td>
        <td class="a">${esc(clip(s.input, 120))}</td><td>${s.status === "ok" ? "" : `<span class="pill red">${esc(s.status)}</span>`}</td></tr>`).join("")}</tbody></table>`
      : `<div class="empty">No tool calls yet.</div>`}`;
}

// ---------------- harness (Week 2) ----------------
// Every harness part, what it did across the turns in memory, and its latest events (click → that turn's graph).

const MEMORY_FILES = [
  ["gate", "Retrieval gate", "does this turn need memory?", "planner reply (\"memory\": true)",
   "decided once per turn by the planner; a message about the past always opens it", "closed: specialists get no semantic or episodic memory"],
  ["semantic", "Semantic", "facts about the shopper", "memory/<shopper>/profile.json",
   "written by the planner and by consolidation, after the write guard", "read when the gate is open; goes into <shopper_profile>"],
  ["episodic", "Episodic", "what happened in past sessions", "memory/<shopper>/episodes.json",
   "written at the end of every turn; consolidation adds a summary", "read when the gate is open and a session matches, or the shopper asks about the past"],
  ["procedural", "Procedural", "how to do things", "prompts/playbooks.json + skills/*/SKILL.md",
   "authored by hand; loaded at startup, never written by the agent", "ranked by agent and trigger words for each specialist; goes into <playbook>"],
  ["consolidation", "Consolidation", "chat log → facts + summaries", "memory/<shopper>/chat_log.json",
   "every exchange appended at the end of the turn", "every N exchanges one background LLM call distills it"],
  ["session", "Session state", "this chat, incl. a paused confirmation", "memory/checkpoints.pkl",
   "written after every turn (LangGraph checkpoint)", "read when the same chat continues, also after a restart"],
];

function harnessView(status) {
  const all = checks("harness");
  const turnsWith = (k) => new Set(all.filter((c) => c.harness === k).map((c) => c.trace)).size;
  const cards = HARNESS.map(([k, name, what]) => {
    const list = all.filter((c) => c.harness === k);
    const by = (o) => list.filter((c) => c.outcome === o).length;
    const stepped = list.filter((c) => c.outcome !== "pass").length;
    const recent = list.filter((c) => c.outcome !== "pass").slice(0, 5);
    return `<div class="hsec h-${k}">
      <div class="hs-head">${hpill(k, name)}<span class="hs-what">${esc(what)}</span></div>
      <div class="hs-why"><b>Without it:</b> ${esc(WHY[k])}</div>
      <div class="hs-nums"><div><b>${list.length}</b><span>events</span></div><div><b>${turnsWith(k)}</b><span>turns</span></div>
        <div><b>${stepped}</b><span>stepped in</span></div>${["acted", "retry", "blocked", "fail", "stop"].filter(by).map((o) => `<div>${opill(o)}<span>×${by(o)}</span></div>`).join("")}</div>
      ${recent.length ? `<div class="hs-list">${recent.map((c) => `<div class="hs-ev" onclick="go('${c.trace}')">${opill(c.outcome)} <span>${esc(c.name)}</span><small>${esc(clip(c.detail, 150))}</small></div>`).join("")}</div>`
        : `<div class="note">${list.length ? "Every event passed; nothing needed stopping." : "Not used yet in the turns in memory."}</div>`}
    </div>`;
  }).join("");
  const b = (state.topo || {}).budget || {};
  return `
    <h1 class="title">Harness <small>— the runtime around the model</small></h1>${status}
    <p class="lead">Six parts wrap every turn. Each time one acts it writes a span to the turn's trace (the orange steps in <a href="#graph">Graph</a>), with an outcome:
      ${["pass", "acted", "retry", "blocked", "fail", "stop"].map(opill).join(" ")}. Budget per turn: ${b.max_llm_calls || 10} LLM calls · ${b.max_tool_calls || 8} tool calls · $${b.max_cost_usd || 0.15} (estimated at list price) · tool timeout ${b.tool_timeout_s || 8}s, ${b.tool_retries ?? 2} retries.</p>
    <div class="hsecs">${cards}</div>
    <h4 class="section">How memory is stored — files, no database</h4>
    <table class="mtable"><thead><tr><th>Memory</th><th>File</th><th>When it is populated</th><th>When it is used</th></tr></thead>
    <tbody>${MEMORY_FILES.map(([k, name, what, file, written, read]) => `<tr><td>${hpill("memory", name)}<div class="mwhat">${esc(what)}</div></td>
      <td class="mfile">${esc(file)}</td><td>${esc(written)}</td><td>${esc(read)}</td></tr>`).join("")}</tbody></table>
    <div class="note">Folder: <code>MEMORY_DIR</code> (default <code>memory/</code>; evals use <code>evals/.memory/</code> and turn consolidation off). JSON files are written atomically (temp file + rename).</div>`;
}

// ---------------- start ----------------

(async () => {
  try {
    state.topo = await (await fetch("/api/topology")).json();
    if (state.topo.langsmith_project) $("lsLink").innerHTML = `LangSmith: ${esc(state.topo.langsmith_project)}`;
  } catch { /* drawn without topology */ }
  await poll();
  setInterval(poll, 1000);
})();
