// Agent trace dashboard. Polls the in-memory traces kept by app/tracing.py and draws
// four views: overview (architecture, lit up live), graph (topology + step replay), turns (each
// request's spans) and quality (harness checks and evals).

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const AGENTS = ["discovery", "orders", "support", "general"];
const AGENT_NAME = { discovery: "Discovery", orders: "Cart & orders", support: "Support", general: "General" };
const KIND = { request: "turn", orchestrator: "router", agent: "agent", llm: "llm", tool: "tool", mcp: "mcp", ui: "mcp app", harness: "harness", eval: "eval" };
const ms = (n) => (n == null ? "…" : n >= 1000 ? (n / 1000).toFixed(1) + "s" : Math.round(n) + "ms");
const kfmt = (n) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n || 0));
const clock = (t) => { const d = new Date(t); return `${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")} ${d.toTimeString().slice(0, 8)}`; };

const state = {
  view: (location.hash.slice(1) || "overview"),
  topo: null,
  traces: [],          // summaries, newest first
  details: new Map(),  // id -> full trace (for open / running / latest turns)
  open: new Set(),     // expanded turn ids
  collapsed: new Set(),// collapsed span ids in the turns table
  selSpan: new Map(),  // turn id -> selected span id
  updated: Date.now(),
  sig: "",
  focusId: null,       // graph: turn picked in the dropdown (null = live / latest)
  replay: { step: -1, playing: false, timer: null },
  memSeen: { id: null, ended: 0, hot: new Set() }, // overview: spans finished at the last render, to show "state saved"
};

// ---------------- data ----------------

async function poll() {
  try {
    state.traces = await (await fetch("/api/traces?limit=100")).json();
    state.updated = Date.now();
    const need = new Set(state.open);
    const running = state.traces.filter((t) => t.status === "running");
    running.forEach((t) => need.add(t.id));
    if (state.traces[0]) need.add(state.traces[0].id);
    const latestChat = state.traces.find((t) => t.kind === "chat");
    if (latestChat) need.add(latestChat.id);
    if (state.focusId) need.add(state.focusId);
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

// ---------------- shell ----------------

function render(force) {
  const counts = { turns: state.traces.length, harness: checks("harness").length, evals: checks("eval").length };
  $("navTurns").textContent = counts.turns || "";
  $("navHarness").textContent = counts.harness || "";
  $("navEvals").textContent = counts.evals || "";
  document.querySelectorAll(".side nav a").forEach((a) => a.classList.toggle("on", a.dataset.view === state.view));
  const sig = JSON.stringify([state.view, state.traces, [...state.details.values()].map((d) => [d.id, d.spans.length, d.status, d.spans.filter((s) => !s.end).length]),
    [...state.open], [...state.collapsed], [...state.selSpan], state.focusId, state.replay.step, state.replay.playing]);
  const status = `<div class="status"><span class="dot"></span>live · updated ${Math.round((Date.now() - state.updated) / 1000)}s ago · ${state.traces.length} turns in memory</div>`;
  if (sig === state.sig && !force) {
    const s = document.querySelector(".status");
    if (s) s.outerHTML = status;
    return;
  }
  state.sig = sig;
  const view = { overview, graph, turns, harness: () => quality("harness"), evals: () => quality("eval") }[state.view] || overview;
  const scroll = window.scrollY;
  $("main").innerHTML = view(status);
  window.scrollTo(0, scroll);
}

window.addEventListener("hashchange", () => { state.view = location.hash.slice(1) || "overview"; render(true); window.scrollTo(0, 0); });

function checks(kind) {
  return state.traces.flatMap((t) => t.checks.filter((c) => c.kind === kind).map((c) => ({ ...c, trace: t.id })));
}

const chatTurns = () => state.traces.filter((t) => t.kind === "chat");
const running = () => state.traces.find((t) => t.status === "running");

// ---------------- overview ----------------

function overview(status) {
  const chats = chatTurns();
  const done = chats.filter((t) => t.status !== "running");
  const avg = done.length ? done.reduce((n, t) => n + t.duration_ms, 0) / done.length : 0;
  const tools = state.traces.reduce((n, t) => n + t.tools.length, 0);
  const llm = state.traces.reduce((n, t) => n + t.llm_calls, 0);
  const tokens = state.traces.reduce((n, t) => n + t.tokens, 0);
  const cardClicks = state.traces.filter((t) => t.kind === "card").length;
  const errors = state.traces.filter((t) => t.status === "error").length;

  const routed = Object.fromEntries(AGENTS.map((a) => [a, chats.filter((t) => t.intent === a).length]));
  const total = Object.values(routed).reduce((a, b) => a + b, 0) || 1;
  const latest = state.traces[0] && state.details.get(state.traces[0].id);

  return `
    <h1 class="title">Overview <small>— how each request moves through the agents</small></h1>${status}
    <h4 class="section">Architecture — click any box · lights up live</h4>
    ${architecture()}

    <h4 class="section">Numbers so far</h4>
    <div class="tiles">
      <div class="tile"><div class="label">Turns</div><div class="v">${chats.length}</div><div class="s">${cardClicks} card clicks</div></div>
      <div class="tile"><div class="label">Avg turn</div><div class="v">${ms(avg)}</div><div class="s">shopper waits this long</div></div>
      <div class="tile"><div class="label">LLM calls</div><div class="v">${llm}</div><div class="s">${(llm / (chats.length || 1)).toFixed(1)} per turn</div></div>
      <div class="tile"><div class="label">Tool calls</div><div class="v">${tools}</div><div class="s">via the MCP server</div></div>
      <div class="tile"><div class="label">Tokens</div><div class="v gold">${kfmt(tokens)}</div><div class="s">${kfmt(state.traces.reduce((n, t) => n + (t.cache_read || 0), 0))} read from prompt cache</div></div>
      <div class="tile"><div class="label">Errors</div><div class="v ${errors ? "" : "green"}">${errors}</div><div class="s">${checks("harness").length} harness · ${checks("eval").length} eval checks</div></div>
    </div>

    <h4 class="section">Orchestrator — the hero decision</h4>
    <div class="split">${AGENTS.map((a) => `<div><span class="label">${AGENT_NAME[a]}</span><b class="c-${a}" style="background:none">${Math.round((routed[a] / total) * 100)}%</b></div>`).join("")}</div>
    <div class="splitbar">${AGENTS.map((a) => `<i class="c-${a}" style="width:${(routed[a] / total) * 100}%"></i>`).join("")}</div>
    <div class="note">The intent router picked a specialist for ${chats.length} turn${chats.length === 1 ? "" : "s"}. Each specialist only sees its own tools.</div>


    <h4 class="section">Latest turn</h4>
    ${latest ? latestTurn(latest) : `<div class="empty">No turns yet. Ask something in the <a href="/" target="_blank">store</a> and watch this page.</div>`}`;
}

// Which overview boxes the running turn (or, when idle, the latest turn) has used: "hot", and the one
// working right now: "live". Worked out from the turn's spans, so short steps (a 10 ms tool call) still show.
// "saved" is true right after a step finished: that is when LangGraph's checkpointer writes the thread's state.
function litComponents() {
  const r = running();
  const t = r || state.traces[0];
  const d = t && state.details.get(t.id);
  const hot = new Set(), live = new Set();
  if (!d) return { hot, live, saved: false };
  const by = Object.fromEntries(d.spans.map((s) => [s.id, s]));
  const inRouter = (s) => { let c = by[s.parent]; while (c) { if (c.kind === "orchestrator") return true; c = by[c.parent]; } return false; };
  const parts = (s) => ({
    request: ["entry"],
    orchestrator: ["router"],
    agent: ["agents"],
    llm: ["llm", "prompts", inRouter(s) ? "router" : "agents"],
    tool: ["tools", "mcptools", d.kind === "card" ? "entry" : "agents"],
    mcp: ["tools", "mcptools"],
    ui: ["apps", "entry"],
    harness: ["guards"],
    eval: ["evals"],
  }[s.kind] || []);
  for (const s of d.spans) parts(s).forEach((p) => hot.add(p));
  hot.add("trace");
  if (d.kind === "chat") hot.add("memory");
  if (d.status !== "running" && d.kind === "chat") hot.add("reply");
  let saved = false;
  if (d.status === "running") {
    const open = d.spans.filter((s) => s.end == null && s.kind !== "request");
    const deepest = open.sort((a, b) => b.start - a.start)[0];
    (deepest ? parts(deepest) : ["entry"]).forEach((p) => live.add(p));
    live.add("trace");
    const ended = d.spans.filter((s) => s.end != null).length;
    saved = state.memSeen.id === d.id && ended > state.memSeen.ended;
    // steps like a tool call take ~10 ms, shorter than one refresh: glow whatever was just used
    if (state.memSeen.id === d.id) for (const p of hot) if (!state.memSeen.hot.has(p)) live.add(p);
    state.memSeen = { id: d.id, ended, hot: new Set(hot) };
  }
  return { hot, live, saved };
}

// The whole system on one page: what runs inside the app (harness), the thread memory, where the
// tools and cards live, and how each turn is watched and judged (LLM ops).
function architecture() {
  const topo = state.topo || { agents: {}, models: {}, ui_tools: {}, tools: [] };
  const { hot, live, saved } = litComponents();
  const chats = chatTurns();
  const sessions = new Set(chats.map((t) => t.session_id)).size;
  const toolCalls = state.traces.reduce((n, t) => n + t.tools.length, 0);
  const cardClicks = state.traces.filter((t) => t.kind === "card").length;
  const cached = state.traces.reduce((n, t) => n + (t.cache_read || 0), 0);
  const cards = new Set(Object.values(topo.ui_tools || {})).size;
  const ev = topo.evals;
  const caching = topo.provider === "anthropic" || topo.provider === "openai";
  const lit = (p) => (live.has(p) ? "hot live" : hot.has(p) ? "hot" : "");

  const W = 1240, H = 560;
  const text = (x, y, s, c = "") => `<text class="${c}" x="${x}" y="${y}">${esc(s)}</text>`;
  const box = (x, y, w, h, title, lines, opts = {}) => `<g class="node ${opts.cls || ""}" ${opts.go ? `onclick="go('${opts.go}')" style="cursor:pointer"` : ""}>
    <rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8"/>${text(x + 14, y + 24, title, "bt")}
    ${lines.map((l, i) => text(x + 14, y + 44 + i * 16, l, "sub")).join("")}${opts.extra || ""}</g>`;
  const arrow = (d, c = "") => `<path class="edge ${c}" d="${d}" marker-end="url(#arr)"/>`;
  const label = (x, y, s, c = "") => text(x, y, s, `sub elabel ${c}`);
  const eh = (...p) => (p.some((x) => live.has(x)) ? "flow" : p.every((x) => hot.has(x)) ? "hot" : "");

  let svg = `<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" class="arrowhead"/></marker></defs>`;
  // zones
  svg += `<rect class="zone" x="16" y="40" width="924" height="${H - 52}" rx="14"/>` + text(30, 28, "HARNESS — FastAPI app, one process (:8000) · every turn runs here", "zlabel");
  svg += `<rect class="zone lg solid" x="478" y="70" width="300" height="290" rx="12"/>` + text(492, 86, "LOOP · LangGraph", "zlabel gold");
  svg += `<rect class="zone mcp" x="478" y="392" width="300" height="132" rx="10"/>` + text(492, 386, "COMMERCE MCP SERVER · /mcp", "zlabel teal");
  svg += `<rect class="zone lg solid" x="966" y="40" width="258" height="420" rx="12"/>` + text(980, 28, "LLM OPS — watch, judge, ship", "zlabel gold");

  // arrows (drawn under the boxes)
  svg += arrow("M215,124 L248,124", eh("entry", "memory"));
  svg += arrow("M450,118 L498,118", eh("memory", "router")) + label(456, 110, "load");
  svg += `<path class="edge ${saved ? "flow" : hot.has("memory") && hot.has("agents") ? "hot" : ""}" d="M500,214 L350,214 L350,180" marker-end="url(#arr)"/>` + label(360, 232, "save after every step");
  svg += arrow("M628,144 L628,176", eh("router", "agents")) + label(636, 164, "picks one agent");
  svg += arrow("M600,250 L600,288", eh("agents", "tools")) + arrow("M656,288 L656,252", eh("tools", "agents")) + label(564, 274, "act") + label(664, 274, "result");
  svg += arrow("M778,124 L808,124", eh("reply"));
  svg += arrow("M865,92 C865,48 128,48 128,90", eh("reply")) + label(240, 78, "reply + cards go back the same way");
  svg += arrow("M628,342 L560,410", eh("tools", "mcptools")) + label(636, 372, "tools/call · JSON-RPC");
  svg += `<path class="edge faint ${eh("apps")}" d="M764,456 L865,456 L865,158" marker-end="url(#arr)"/>` + label(870, 300, "card HTML");
  svg += arrow("M920,124 L980,116", eh("reply", "trace")) + label(924, 112, "each turn");
  svg += `<path class="edge faint ${eh("llm")}" d="M778,320 L948,320 L948,512 L968,512" marker-end="url(#arr)"/>` + label(790, 336, "every LLM call");
  svg += `<path class="edge faint" d="M980,428 L958,428 L958,222 L780,222" marker-end="url(#arr)"/>` + label(800, 216, "new prompt · model · config");
  svg += arrow("M1095,152 L1095,170") + arrow("M1095,242 L1095,260") + arrow("M1095,346 L1095,364");

  // harness: entry, thread memory, loop, reply
  svg += box(40, 92, 175, 64, "Entry points", ["store page · CLI · evals", "all call agent.run()"], { go: "turns", cls: lit("entry") });
  svg += box(250, 92, 200, 86, "Working memory", ["per-chat graph state", "{ messages, intent }", `MemorySaver · ${sessions} thread${sessions === 1 ? "" : "s"}`],
    { go: "turns", cls: `${lit("memory")} ${saved ? "live saved" : ""}`, extra: saved ? text(392, 116, "● saved", "sub gold") : "" });
  svg += box(500, 94, 256, 50, "Orchestrator", [`router · ${topo.models.router || ""} · ${chats.length} routed`], { go: "graph", cls: lit("router") });
  svg += `<g class="node ${lit("agents")}" onclick="go('graph')" style="cursor:pointer"><rect x="500" y="178" width="256" height="72" rx="8"/>
    ${text(514, 200, "Sub-agents · ReAct · turns each", "bt")}
    ${AGENTS.map((a, i) => { const x = 518 + (i % 2) * 118, y = 220 + Math.floor(i / 2) * 18;
      return `<circle class="adot c-${a}" cx="${x}" cy="${y - 4}" r="4"/>${text(x + 9, y, `${a} ${chats.filter((t) => t.intent === a).length}`, "sub")}`; }).join("")}</g>`;
  svg += box(500, 290, 256, 52, "Tools", [`${(topo.tools || []).length} MCP tools · ${toolCalls} calls`], { go: "graph", cls: lit("tools") });
  svg += box(808, 92, 112, 64, "Reply", ["→ back to you", "+ cards"], { go: "turns", cls: lit("reply") });
  // MCP server
  svg += box(494, 412, 130, 96, "Tools", [`${(topo.tools || []).length} tools`, "store.py: catalog,", "cart, orders"], { go: "graph", cls: lit("mcptools") });
  svg += box(636, 412, 128, 96, "MCP Apps", [`${cards} ui:// cards`, "shown by the page", `${cardClicks} button clicks`], { go: "graph", cls: lit("apps") });
  // guards + prompts
  svg += box(40, 400, 404, 52, "Harness guards", [`step limit ${topo.max_steps || 12} + fallback reply · next: confirm checkout`], { go: "harness", cls: lit("guards") });
  svg += box(40, 468, 404, 56, "Prompts · prompts/*.txt · cache-friendly", [cached ? `stable prefix reused: ${kfmt(cached)} input tokens read from cache` : caching ? `stable prefix, cache breakpoint on (${topo.provider})` : "stable prefix first · cached where the provider supports it"], { cls: lit("prompts") });

  // LLM ops
  const lsTurn = state.traces.find((t) => t.langsmith_url);
  const lsLine = lsTurn ? `<a href="${esc(lsTurn.langsmith_url)}" target="_blank" rel="noopener"><text class="sub link" x="996" y="140">latest turn in LangSmith ↗</text></a>`
    : `<text class="sub" x="996" y="140">LangSmith ${topo.langsmith_project ? (topo.langsmith_url ? "on" : "on · no run links") : "off"}<title>${topo.langsmith_project && !topo.langsmith_url ? "Set LANGSMITH_PROJECT_URL in .env (the project page URL from your browser) to link each turn to its LangSmith run." : ""}</title></text>`;
  svg += `<g class="node ${lit("trace")}"><rect x="982" y="80" width="226" height="72" rx="8"/>${text(996, 104, "Trace", "bt")}
    <text class="sub" x="996" y="124" onclick="go('turns')" style="cursor:pointer">every turn · ${state.traces.length} in memory · json</text>${lsLine}</g>`;
  svg += `<g class="node"><rect x="982" y="170" width="226" height="72" rx="8"/>${text(996, 194, "Observability", "bt")}
    <a href="#turns"><text class="sub link" x="996" y="216">Turns</text></a><text class="sub" x="1036" y="216">·</text>
    <a href="#graph"><text class="sub link" x="1046" y="216">Graph</text></a><text class="sub" x="1090" y="216">·</text>
    <a href="#harness"><text class="sub link" x="1100" y="216">Harness</text></a>
    ${text(996, 232, "live, from the traces", "sub")}</g>`;
  svg += box(982, 260, 226, 86, "Evals", [ev ? `offline: ${ev.passed}/${ev.cases} cases passed` : "offline: 15 cases · evals/run.py", ev ? `last run ${ev.run_at}` : "not run yet", "online (live turns): not yet"], { go: "evals", cls: lit("evals") });
  svg += box(982, 364, 226, 72, "Release", ["manual today", "next: evals gate each deploy"], { cls: "dashed" });
  svg += box(970, 478, 254, 68, "LLM · outside the app", [topo.provider === "anthropic" ? "Anthropic API" : topo.provider === "openai" ? "OpenAI API" : "subAPI → Claude (your login)", `agents ${topo.models.agents || ""} · router ${topo.models.router || ""}`], { cls: `ext ${lit("llm")}` });

  return `<div class="graph overview"><svg viewBox="0 0 ${W} ${H}">${svg}</svg></div>
    <div class="legend"><span style="color:var(--gold)">gold = used by the ${running() ? "running" : "latest"} turn · glow = working now</span><span>● saved = the thread's state was just written</span></div>`;
}

window.go = (view) => { location.hash = view; };

function latestTurn(t) {
  const routedTo = t.kind === "card" ? "UI action · no LLM" : t.intent ? AGENT_NAME[t.intent] : "routing…";
  return `<div class="latest">
    <div class="q">${esc(t.message)}</div>
    <div class="chips"><span class="pill agent-${esc(t.kind === "card" ? "card" : t.intent || "")}">${esc(routedTo)}</span>
      ${t.tools.map((x) => `<span class="pill na">${esc(x)}</span>`).join("")}${t.status === "running" ? `<span class="pill run">running</span>` : ""}</div>
    <div class="r">${esc(t.reply || (t.status === "running" ? "Working on it…" : ""))}</div>
    <div class="m">${clock(t.started)} · ${ms(t.duration_ms)} · ${t.llm_calls} LLM · ${t.tools.length} tools · ${kfmt(t.tokens)} tokens · <a href="#turns" onclick="openTurn('${t.id}')">open trace</a>${t.langsmith_url ? ` · <a href="${esc(t.langsmith_url)}" target="_blank" rel="noopener">LangSmith ↗</a>` : ""}</div>
  </div>`;
}

// ---------------- graph ----------------
// Drawn the way it runs: the browser sends a message into one FastAPI process that holds
// both the LangGraph agents and the MCP server (with every tool). The LLM gateway is outside.
// Pick a turn and replay it: each step lights the boxes and the edge it used.

function focusTrace() {
  const live = running();
  if (!state.focusId && live && live.kind === "chat") return live;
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
    r.timer = setInterval(() => { if (r.step >= n - 1) stopReplay(); else r.step++; render(true); }, 1200);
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

const clip = (v, n = 140) => { const s = v == null ? "" : typeof v === "string" ? v : JSON.stringify(v); return s.length > n ? s.slice(0, n) + "…" : s; };

// One trace → the steps a person would narrate: who decided what, which tool ran, what came back.
function replaySteps(d) {
  if (!d) return [];
  const by = Object.fromEntries(d.spans.map((s) => [s.id, s]));
  const owner = (s) => { let c = by[s.parent]; while (c) { if (c.kind === "agent") return c.agent; if (c.kind === "orchestrator") return "router"; c = by[c.parent]; } return null; };
  const t0 = d.started, steps = [];
  for (const s of [...d.spans].sort((a, b) => a.start - b.start)) {
    const base = { id: s.id, at: s.start - t0, took: s.end ? s.end - s.start : null, status: s.status, kind: s.kind };
    if (s.kind === "request") {
      steps.push({ ...base, took: null, nodes: ["start"], edges: [], title: "Shopper message arrives", detail: d.message });
    } else if (s.kind === "orchestrator") {
      const llm = d.spans.find((x) => x.parent === s.id && x.kind === "llm");
      steps.push({ ...base, nodes: ["router", "llm"], edges: ["start>router", "router>llm"], tokens: llm && llm.tokens,
        title: `Router reads the chat → picks ${AGENT_NAME[s.routed_to] || s.routed_to || "…"}`,
        detail: `One ${state.topo.models.router} call. Its only job is choosing the specialist; it calls no tools.` });
    } else if (s.kind === "llm" && owner(s) === "router") {
      continue; // shown as part of the router step
    } else if (s.kind === "agent") {
      const tools = state.topo.agents[s.agent] || [];
      steps.push({ ...base, nodes: [s.agent], edges: [`router>${s.agent}`], title: `Handed to the ${AGENT_NAME[s.agent] || s.name} agent`,
        detail: tools.length ? `It may only use: ${tools.join(", ")}` : "No tools: it answers directly." });
    } else if (s.kind === "llm") {
      const a = owner(s), calls = s.tool_calls || [];
      steps.push({ ...base, nodes: [a, "llm"], edges: [`${a}>llm`], tokens: s.tokens,
        title: calls.length ? `${AGENT_NAME[a] || a} thinks → decides to call ${calls.map((c) => c.name).join(", ")}` : `${AGENT_NAME[a] || a} thinks → writes the answer`,
        detail: calls.length ? calls.map((c) => `${c.name}(${clip(c.args, 160)})`).join("\n") : clip(s.output, 300) });
    } else if (s.kind === "tool") {
      const a = owner(s);
      steps.push({ ...base, nodes: [a, `tool:${s.name}`], edges: [`${a}>tool:${s.name}`], title: `MCP tools/call · ${s.name}`,
        detail: `arguments ${clip(s.input, 160)}\nresult    ${clip(s.output, 260)}` });
    } else if (s.kind === "ui") {
      const parent = by[s.parent] || {};
      if (s.name.startsWith("Result linked to card")) {
        steps.push({ ...base, nodes: ["ui"], edges: [], app: s.name.split("· ")[1], tool: parent.name, agent: owner(s),
          title: `Tool result is linked to an MCP App · ${s.name.split("· ")[1]}`,
          detail: "The tool declares _meta.ui.resourceUri, so its result is shown as a card. The card data skips the LLM." });
      } else if (s.name.startsWith("MCP App rendered")) {
        steps.push({ ...base, nodes: ["browser"], edges: [], app: s.name.split("· ")[1], title: `Store page renders the MCP App · ${s.name.split("· ")[1]}`,
          detail: `The store page is the MCP Apps host. ${clip(s.input, 260)}` });
      } else if (parent.kind === "ui" && parent.name.startsWith("MCP App rendered")) {
        const read = s.name.startsWith("resources/read");
        steps.push({ ...base, nodes: read ? ["ui", "browser"] : ["browser"], edges: read ? ["ui>browser"] : [], sub: true, app: parent.name.split("· ")[1],
          title: `↳ ${s.name}`, detail: clip(s.output, 300) });
      } else if (s.name.startsWith("Card button → tools/call")) {
        steps.push({ ...base, nodes: ["browser", `tool:${s.tool}`], edges: [`browser>tool:${s.tool}`], app: (state.topo.ui_tools || {})[s.tool], tool: s.tool,
          title: `Shopper clicks a card button → tools/call ${s.tool} (no LLM)`,
          detail: `arguments ${clip(s.input, 160)}\nresult    ${clip(s.output, 260)}` });
      } else {
        steps.push({ ...base, nodes: ["browser", "start"], edges: [], title: s.name, detail: clip(s.input, 300) });
      }
    } else if (s.kind === "harness" || s.kind === "eval") {
      steps.push({ ...base, nodes: [], edges: [], title: `${s.kind} · ${s.name}: ${s.status === "ok" ? "pass" : "fail"}`, detail: clip(s.output, 300) });
    }
  }
  if (d.status !== "running") {
    steps.push({ id: "end", kind: "end", at: (d.ended || Date.now()) - t0, took: null, status: d.status, nodes: ["end"],
      edges: d.intent && AGENTS.includes(d.intent) ? [`${d.intent}>end`] : [],
      title: d.status === "ok" ? "Reply goes back to the shopper" : "Turn ended with an error", detail: clip(d.reply || d.error, 400) });
  }
  // the page renders cards (and the shopper clicks them) after the reply, so order by time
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
  const hot = new Set(shown.flatMap((s) => s.nodes).filter(Boolean));
  const hotE = new Set(shown.flatMap((s) => s.edges));
  const liveN = new Set(now ? now.nodes : []), liveE = new Set(now ? now.edges : []);
  const cls = (n) => (liveN.has(n) ? "hot live" : hot.has(n) ? "hot" : "");
  const ecls = (e) => (liveE.has(e) ? "flow" : hotE.has(e) ? "hot" : "");

  // per-turn counts for the focused turn
  // A tool line is keyed "agent:tool". Card clicks have no agent: they go to the first group that has the tool.
  const groupOf = (tool) => AGENTS.find((a) => (topo.agents[a] || []).includes(tool));
  const toolKey = (s) => s.kind === "tool" ? `${s.nodes[0]}:${s.nodes[1].slice(5)}`
    : (s.edges || []).filter((e) => e.startsWith("browser>tool:")).map((e) => { const t = e.slice(13); return `${groupOf(t)}:${t}`; })[0];
  const loops = {}, used = {}, hotT = new Set(), hotApp = new Set();
  for (const s of shown) {
    if (s.kind === "llm") loops[s.nodes[0]] = (loops[s.nodes[0]] || 0) + 1;
    const k = toolKey(s);
    if (k) { used[k] = (used[k] || 0) + 1; hotT.add(k); }
    if (s.app) hotApp.add(s.app);
  }
  const liveT = now ? toolKey(now) : null;
  const liveApp = now && now.app;
  // the tool → card line that is active in this step: the tool result being linked, or a card button calling its tool
  const liveLink = now && now.app && now.tool ? `${now.agent || groupOf(now.tool)}:${now.tool}` : null;
  const totals = {};
  for (const t of state.traces) for (const c of t.tool_calls) {
    const k = `${c.agent || groupOf(c.tool)}:${c.tool}`;
    totals[k] = (totals[k] || 0) + 1;
  }
  const sharedWith = (a, t) => AGENTS.filter((o) => o !== a && (topo.agents[o] || []).includes(t));

  // layout: one row per agent; its tool group sits in the MCP server zone on the same row,
  // and tools with a UI resource connect to their MCP App card in the column on the right.
  const W = 1200, line = 18, top = 176, gap = 16;
  const rows = AGENTS.map((a) => ({ a, tools: topo.agents[a] || [] }));
  let y0 = top;
  for (const row of rows) {
    row.h = Math.max(74, 34 + row.tools.length * line);
    row.y = y0 + row.h / 2;
    y0 += row.h + gap;
  }
  const extra = (topo.tools || []).filter((t) => !groupOf(t)); // e.g. list_categories (read once at startup)
  const H = y0 + 40;
  const cy = (rows[0].y + rows[rows.length - 1].y) / 2;
  const R = { x: 124, w: 164, h: 60 }, A = { x: 318, w: 192, h: 70 }, busX = 548, endY = H - 50;
  const G = { x: 644, w: 296 }, C = { x: 984, w: 182, h: 58 };
  const LLM = { x: 420, y: 12, w: 380, h: 54 }, B = { x: 18, y: 12, w: 360, h: 54 }, lane = 86, rightX = 1186;
  const toolY = (a, t) => { const row = rows.find((r) => r.a === a); return row.y - row.h / 2 + 32 + row.tools.indexOf(t) * line; };

  // MCP App cards: each sits level with the tools that use it, nudged apart so they never overlap
  const CARD_NAME = { "product-grid.html": "Product grid", "compare.html": "Comparison", "cart.html": "Cart", "orders.html": "Order tracker" };
  const cards = [...new Set(Object.values(topo.ui_tools || {}))].map((file) => {
    const users = rows.flatMap((r) => r.tools.filter((t) => topo.ui_tools[t] === file).map((t) => [r.a, t]));
    return { file, users, y: users.reduce((n, [a, t]) => n + toolY(a, t), 0) / (users.length || 1) };
  }).sort((p, q) => p.y - q.y);
  cards.forEach((c, i) => { c.y = Math.max(c.y, i ? cards[i - 1].y + C.h + 14 : 196 + C.h / 2); });
  const cardY = Object.fromEntries(cards.map((c) => [c.file, c.y]));

  const curve = (x1, y1, x2, y2) => { const mx = (x1 + x2) / 2; return `M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`; };
  const vcurve = (x1, y1, x2, y2) => { const my = (y1 + y2) / 2; return `M${x1},${y1} C${x1},${my} ${x2},${my} ${x2},${y2}`; };
  const path = (dd, c) => `<path class="edge ${c}" d="${dd}"/>`;
  const text = (x, y, s, c = "") => `<text class="${c}" x="${x}" y="${y}">${esc(s)}</text>`;

  let back = "", edges = "", nodes = "";
  // zones
  back += `<rect class="zone appz" x="104" y="104" width="${W - 116}" height="${H - 114}" rx="12"/>${text(120, 124, "FASTAPI APP · ONE PROCESS · :8000", "zlabel")}`;
  back += `<rect class="zone lg" x="114" y="136" width="${busX + 56 - 114}" height="${H - 160}" rx="10"/>${text(128, 156, "LANGGRAPH · app/agent.py", "zlabel gold")}`;
  back += `<rect class="zone mcp" x="${G.x - 16}" y="136" width="${W - 26 - (G.x - 16)}" height="${H - 160}" rx="10"/>${text(G.x - 2, 156, "COMMERCE MCP SERVER · /mcp", "zlabel teal")}`;
  back += `<rect class="zone apps" x="${C.x - 10}" y="164" width="${C.w + 20}" height="${H - 196}" rx="8"/>${text(C.x, 182, "MCP APPS · ui://", "zlabel pink")}`;
  back += path(`M${LLM.x + LLM.w / 2},${LLM.y + LLM.h} L${LLM.x + LLM.w / 2},104`, "faint");

  edges += path(curve(96, cy, R.x, cy), ecls("start>router"));
  for (const { a, y, tools } of rows) {
    edges += path(curve(R.x + R.w, cy, A.x, y), `choice ${ecls(`router>${a}`)}`);
    // agent → its tool group (one MCP connection per agent)
    const toolHot = [...hotT].some((k) => k.startsWith(a + ":")), toolLive = liveT && liveT.startsWith(a + ":") && now.kind === "tool";
    if (tools.length) edges += path(`M${A.x + A.w},${y} L${G.x},${y}`, toolLive ? "flow" : toolHot ? "hot" : "");
    // agent → END (reply bus)
    edges += path(`M${A.x + A.w},${y + 22} L${busX - 10},${y + 22} Q${busX},${y + 22} ${busX},${y + 32} L${busX},${endY - 16}`, `thin ${ecls(`${a}>end`)}`);
    // tool → its MCP App card
    for (const t of tools) if (topo.ui_tools[t]) {
      const k = `${a}:${t}`;
      edges += path(curve(G.x + G.w, toolY(a, t), C.x, cardY[topo.ui_tools[t]]), `applink ${liveLink === k ? "flow" : hotT.has(k) && hotApp.has(topo.ui_tools[t]) ? "hot" : ""}`);
    }
  }
  // LLM edges: only for the step being shown, so the picture stays readable
  if (liveE.has("router>llm")) edges += path(vcurve(R.x + R.w / 2, cy - R.h / 2, LLM.x + 40, LLM.y + LLM.h), "flow");
  for (const { a, y } of rows) if (liveE.has(`${a}>llm`)) edges += path(vcurve(A.x + A.w / 2, y - A.h / 2, LLM.x + LLM.w - 60, LLM.y + LLM.h), "flow");
  // store page ⇄ an MCP App card, along the lane above the app box (only for the step shown)
  if (liveApp && cardY[liveApp] && (now.nodes || []).includes("browser")) {
    const y = cardY[liveApp];
    edges += path(`M${C.x + C.w},${y} L${rightX},${y} L${rightX},${lane} L${B.x + 150},${lane} L${B.x + 150},${B.y + B.h}`, "flow");
  }

  // nodes
  const box = (x, y, w, h, c, lines, rx = 8) => `<g class="node ${c}"><rect x="${x}" y="${y - h / 2}" width="${w}" height="${h}" rx="${rx}"/>${lines}</g>`;
  nodes += box(18, cy, 78, 34, `pill-node ${cls("start")}`, text(57, cy + 4, "START", "mid"), 17);
  nodes += box(R.x, cy, R.w, R.h, cls("router"), text(R.x + 12, cy - 6, "Orchestrator") + text(R.x + 12, cy + 13, `router · ${topo.models.router}`, "sub"));
  for (const { a, y, h, tools } of rows) {
    const l = loops[a];
    nodes += box(A.x, y, A.w, A.h, cls(a), `<circle class="adot c-${a}" cx="${A.x + 14}" cy="${y - 15}" r="4"/>`
      + text(A.x + 24, y - 11, `${AGENT_NAME[a]} agent`)
      + text(A.x + 12, y + 7, tools.length ? `ReAct · LLM ⇄ tools` : "one LLM call", "sub")
      + (l ? text(A.x + 12, y + 24, `↻ ${l} LLM step${l > 1 ? "s" : ""} this turn`, "sub gold") : ""));
    // its tool group
    const anyHot = tools.some((t) => hotT.has(`${a}:${t}`));
    const lines = tools.map((t) => {
      const k = `${a}:${t}`, ty = toolY(a, t), u = used[k], others = sharedWith(a, t);
      const c = liveT === k ? "tline live" : hotT.has(k) ? "tline hot" : "tline";
      const tagX = G.x + 14 + t.length * 6.9 + 8;
      const shared = others.length ? `<g class="shared"><title>shared with ${others.map((o) => AGENT_NAME[o]).join(", ")}</title>`
        + text(tagX, ty, "shared", "sub tag") + others.map((o, j) => `<circle class="adot c-${o}" cx="${tagX + 46 + j * 9}" cy="${ty - 4}" r="3"/>`).join("") + `</g>` : "";
      return `<g class="${c}">${liveT === k || hotT.has(k) ? `<rect class="tbg" x="${G.x + 6}" y="${ty - 12}" width="${G.w - 12}" height="16" rx="3"/>` : ""}`
        + text(G.x + 14, ty, t, "mono") + shared
        + text(G.x + G.w - 12, ty, `${u ? `×${u} now · ` : ""}${totals[k] || 0} total`, `sub end ${u ? "gold" : ""}`)
        + (topo.ui_tools[t] ? `<circle class="appdot" cx="${G.x + G.w}" cy="${ty - 4}" r="3"/>` : "") + `</g>`;
    }).join("");
    nodes += tools.length
      ? box(G.x, y, G.w, h, `group ${anyHot ? "hot" : ""}`, `<circle class="adot c-${a}" cx="${G.x + 14}" cy="${y - h / 2 + 14}" r="3.5"/>`
        + text(G.x + 24, y - h / 2 + 18, `${AGENT_NAME[a].toUpperCase()} · ${tools.length} TOOLS`, "zlabel") + lines)
      : text(G.x + 4, y + 4, "— no tools: answers from the chat alone", "sub");
  }
  // MCP App cards, drawn as small windows
  for (const c of cards) {
    const k = liveApp === c.file ? "hot live" : hotApp.has(c.file) ? "hot" : "";
    const x = C.x, y = c.y - C.h / 2;
    nodes += `<g class="node appcard ${k}"><rect x="${x}" y="${y}" width="${C.w}" height="${C.h}" rx="7"/>
      <path class="chrome" d="M${x},${y + 16} L${x + C.w},${y + 16}"/>
      <circle class="wdot" cx="${x + 10}" cy="${y + 8}" r="2.4"/><circle class="wdot" cx="${x + 18}" cy="${y + 8}" r="2.4"/><circle class="wdot" cx="${x + 26}" cy="${y + 8}" r="2.4"/>
      ${text(x + 36, y + 11.5, `ui://${c.file}`, "sub tiny")}
      ${text(x + 10, y + 34, `▣ ${CARD_NAME[c.file] || c.file}`)}
      ${(() => { const names = [...new Set(c.users.map(([, t]) => t))];
        return `<title>shown by ${names.join(", ")}</title>` + text(x + 10, y + 49, names.length === 1 ? names[0] : `${names.length} tools · hover to list`, "sub"); })()}</g>`;
  }
  if (extra.length) nodes += text(G.x, H - 34, `${extra.join(", ")}: read once at startup, not given to any agent`, "sub");
  nodes += box(busX - 52, endY, 104, 32, `pill-node ${cls("end")}`, text(busX, endY + 4, "END · reply", "mid"), 16);
  nodes += box(B.x, B.y + B.h / 2, B.w, B.h, `ext browser ${cls("browser")}`, text(B.x + 12, B.y + 22, "Store page · the MCP Apps host (browser)")
    + text(B.x + 12, B.y + 41, "shows the ▣ cards · card buttons call tools", "sub"));
  nodes += box(LLM.x, LLM.y + LLM.h / 2, LLM.w, LLM.h, `ext ${cls("llm")}`, text(LLM.x + 12, LLM.y + 22, `LLM · ${topo.provider === "anthropic" ? "Anthropic API" : topo.provider === "openai" ? "OpenAI API" : "subAPI :8787 → Claude"}`)
    + text(LLM.x + 12, LLM.y + 41, `outside the app · router ${topo.models.router} · agents ${topo.models.agents}`, "sub"));

  const picker = `<select onchange="focusTurn(this.value)">
      <option value="" ${state.focusId ? "" : "selected"}>${running() ? "Live turn (following)" : "Latest turn"}</option>
      ${chatTurns().slice(0, 25).map((t) => `<option value="${t.id}" ${state.focusId === t.id ? "selected" : ""}>${esc(clock(t.started).slice(6))} · ${esc(clip(t.message, 60))}</option>`).join("")}
    </select>`;
  const controls = `<div class="rbar">${picker}
      <button onclick="replay('${r.playing ? "pause" : "play"}')">${r.playing ? "❚❚ Pause" : "▶ Replay"}</button>
      <button onclick="replay('prev')" title="previous step (←)">◀</button><button onclick="replay('next')" title="next step (→)">▶</button>
      <button onclick="replay('all')" ${cur < 0 ? "disabled" : ""}>Show whole turn</button>
      <span class="sub">${steps.length ? (cur >= 0 ? `step ${cur + 1} of ${steps.length}` : `${steps.length} steps`) : ""}${isLive ? " · live" : ""}</span></div>`;

  const total = d ? Math.max((d.ended || Date.now()) - d.started, 1) : 1;
  const strip = steps.length ? `<div class="strip">${steps.map((s, i) => `
      <div class="step ${i === cur ? "on" : ""} ${cur >= 0 && i > cur ? "later" : ""} ${s.sub ? "subs" : ""} k-${s.kind}" onclick="replay('go', ${i})">
        <span class="n">${i + 1}</span><span class="at">+${ms(s.at)}</span>
        <span class="tt">${esc(s.title)}${s.status === "error" ? ` <span class="pill fail">error</span>` : ""}</span>
        <span class="tk">${s.tokens && s.tokens.total ? kfmt(s.tokens.total) + " tok" : ""}</span>
        <span class="du">${s.took != null ? ms(s.took) : ""}</span>
        <span class="tl"><i style="left:${(s.at / total) * 100}%;width:${Math.max(((s.took || 0) / total) * 100, 0.8)}%"></i></span>
      </div>${i === cur && s.detail ? `<pre class="sdetail">${esc(s.detail)}</pre>` : ""}`).join("")}</div>`
    : `<div class="empty">No turn yet. Ask something in the <a href="/" target="_blank">store</a>.</div>`;

  return `
    <h1 class="title">Graph <small>— where each step runs</small></h1>${status}
    <p class="lead">Drawn the way the code runs: one FastAPI process holds the LangGraph agents <b>and</b> the MCP server with every tool; only the LLM is outside. Each agent sits next to the tools it may call (grouped per agent; all served by the one MCP server). Tools with a UI resource connect to their MCP App card on the right. The store page (top left) is the MCP Apps host: it renders tool results as cards and sends card clicks straight to the MCP server. Pick a turn and press <b>Replay</b> to walk through it step by step (← → or space).</p>
    ${controls}
    ${focus ? `<div class="q-now">“${esc(focus.message)}”</div>` : ""}
    <div class="graph"><svg viewBox="0 0 ${W} ${H}">${back}${edges}${nodes}</svg></div>
    <div class="legend"><span>- - router's choice</span><span>— agent → its tools on the MCP server</span><span style="color:var(--gold)">gold = used in this turn · glow = this step</span><span>×n this turn · total all turns</span><span>shared ● = another agent may call it too</span><span style="color:var(--pink)">● → ▣ tool shows its result in an MCP App card</span></div>
    <h4 class="section">Steps${d ? ` · ${ms(d.duration_ms)} · ${d.llm_calls} LLM · ${d.tools.length} tools · ${kfmt(d.tokens)} tokens` : ""}${d && d.langsmith_url ? ` · <a class="ls" href="${esc(d.langsmith_url)}" target="_blank" rel="noopener">same turn in LangSmith ↗</a>` : ""}</h4>
    ${strip}`;
}

// ---------------- turns ----------------

window.openTurn = (id) => { state.open.add(id); };
window.toggleTurn = (id) => { state.open.has(id) ? state.open.delete(id) : state.open.add(id); poll(); };
window.toggleSpan = (ev, id) => { ev.stopPropagation(); state.collapsed.has(id) ? state.collapsed.delete(id) : state.collapsed.add(id); render(true); };
window.pickSpan = (turn, id) => { state.selSpan.set(turn, id); render(true); };

function turns(status) {
  if (!state.traces.length) return `<h1 class="title">Turns</h1>${status}<div class="empty">No turns yet. Ask something in the <a href="/" target="_blank">store</a>; it shows up here live.</div>`;
  return `
    <h1 class="title">Turns <small>— what each request did</small></h1>${status}
    <p class="lead">A trace is the record of one turn: which agent the orchestrator picked, every LLM call, tool call, MCP request and UI card, with time and tokens. Harness and eval checks show as chips. Open a turn to see it.</p>
    ${state.traces.map(turnRow).join("")}`;
}

function checkBadge(t) {
  const list = t.checks;
  if (!list.length) return `<span class="pill na">no checks yet</span>`;
  const ok = list.filter((c) => c.status === "ok").length;
  return `<span class="pill ${ok === list.length ? "pass" : "fail"}">${ok} of ${list.length} checks</span>`;
}

function turnRow(t) {
  const open = state.open.has(t.id);
  const route = t.kind === "card" ? `<span class="pill agent-card">UI action · no LLM</span>` : t.intent ? `<span class="pill agent-${esc(t.intent)}">${esc(AGENT_NAME[t.intent])}</span>` : `<span class="pill run">routing…</span>`;
  const head = `<div class="turn-head" onclick="toggleTurn('${t.id}')">
      <div class="time">${clock(t.started)}</div>
      <div><div class="q">${esc(t.message)}</div>
      <div class="meta">${route}${checkBadge(t)}<span>· ${ms(t.duration_ms)} · ${t.llm_calls} LLM · ${t.tools.length} tool${t.tools.length === 1 ? "" : "s"} · ${kfmt(t.tokens)} tokens</span>
        ${t.langsmith_url ? `<a class="ls" href="${esc(t.langsmith_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">LangSmith ↗</a>` : ""}
        ${t.status === "running" ? `<span class="pill run">live · ${esc(t.active ? KIND[t.active.kind] + " " + t.active.name : "")}</span>` : t.status === "error" ? `<span class="pill fail">error</span>` : ""}</div></div>
    </div>`;
  const d = state.details.get(t.id);
  return `<div class="turn ${open ? "open" : ""} ${t.status === "running" ? "running" : ""}">${head}${open && d ? turnBody(d) : ""}</div>`;
}

function ordered(spans) {
  const kids = new Map();
  for (const s of spans) { const k = s.parent || "root"; if (!kids.has(k)) kids.set(k, []); kids.get(k).push(s); }
  for (const list of kids.values()) list.sort((a, b) => a.start - b.start);
  const out = [];
  const walk = (parent, depth, hidden) => (kids.get(parent) || []).forEach((s) => {
    if (!hidden) out.push({ ...s, depth, hasKids: kids.has(s.id) });
    walk(s.id, depth + 1, hidden || state.collapsed.has(s.id));
  });
  walk("root", 0, false);
  return out;
}

function turnBody(t) {
  const rows = ordered(t.spans);
  const t0 = t.started, total = Math.max((t.ended || Date.now()) - t0, 1);
  const dur = (s) => (s.end || Date.now()) - s.start;
  const leaves = t.spans.filter((s) => !["request", "agent", "orchestrator"].includes(s.kind) && s.end);
  const slowest = leaves.sort((a, b) => dur(b) - dur(a))[0];
  const llms = t.spans.filter((s) => s.kind === "llm" && s.tokens);
  const heaviest = llms.sort((a, b) => (b.tokens.total || 0) - (a.tokens.total || 0))[0];
  const sel = state.selSpan.get(t.id);
  const selSpan = t.spans.find((s) => s.id === sel);

  const path = ["question"];
  const router = t.spans.find((s) => s.kind === "orchestrator");
  if (router) path.push(`<b>router → ${esc(router.routed_to || "…")}</b>`);
  t.spans.filter((s) => s.kind === "tool").forEach((s) => path.push(esc(s.name)));
  if (t.spans.some((s) => s.kind === "ui")) path.push("card");
  path.push(t.status === "running" ? "…" : "reply");

  const h = t.spans.filter((s) => s.kind === "harness" && s.end), e = t.spans.filter((s) => s.kind === "eval" && s.end);
  const chip = (s) => `<span class="pill ${s.status === "ok" ? "pass" : "fail"}">${esc(s.name)}: ${s.status === "ok" ? "pass" : "fail"}</span>`;
  const chips = [
    ...h.map(chip), ...e.map(chip),
    h.length ? "" : `<span class="pill na">harness: not added yet</span>`,
  ].join("");

  return `<div class="turn-body">
    <div class="path">${path.join(" → ")} · ${ms(t.duration_ms)} · ${kfmt(t.tokens)} tokens</div>
    <div class="chips">${chips}</div>
    <table class="spans"><thead><tr><th>Kind</th><th>Name</th><th>0s <span style="float:right">${ms(total)}</span></th><th style="text-align:right">Time</th><th style="text-align:right">Tokens</th></tr></thead>
    <tbody>${rows.map((s) => {
      const left = ((s.start - t0) / total) * 100, width = Math.max((dur(s) / total) * 100, 0.6);
      const kind = s.status === "error" ? "k-harness" : `k-${s.kind}`;
      const caret = s.hasKids ? `<span class="caret" onclick="toggleSpan(event,'${s.id}')">${state.collapsed.has(s.id) ? "▸" : "▾"}</span>` : `<span class="caret"></span>`;
      const tags = (slowest && s.id === slowest.id ? `<span class="tag">slowest</span>` : "") + (heaviest && s.id === heaviest.id ? `<span class="tag">most tokens</span>` : "");
      const sub = s.kind === "llm" && s.tool_calls ? ` <span class="tw">→ ${esc(s.tool_calls.map((c) => c.name).join(", "))}</span>` : s.kind === "orchestrator" && s.routed_to ? ` <span class="tw">→ ${esc(s.routed_to)}</span>` : "";
      return `<tr class="row ${s.id === sel ? "sel" : ""}" onclick="pickSpan('${t.id}','${s.id}')">
        <td class="kind ${kind}">${esc(KIND[s.kind] || s.kind)}</td>
        <td class="name" style="padding-left:${8 + s.depth * 16}px">${caret}${esc(s.name)}${sub}${tags}</td>
        <td class="bar ${kind}"><div class="seg"><i class="${s.end ? "" : "run"}" style="left:${left}%;width:${width}%"></i></div></td>
        <td class="num">${s.end ? ms(dur(s)) : "running"}</td>
        <td class="num">${s.tokens && s.tokens.total ? kfmt(s.tokens.total) : ""}</td></tr>`;
    }).join("")}
    <tr><td></td><td><b>total</b></td><td></td><td class="num"><b>${ms(t.duration_ms)}</b></td><td class="num"><b>${kfmt(t.tokens)}</b></td></tr></tbody></table>
    ${selSpan ? spanDetail(selSpan) : `<div class="note">Click a row to see its input and output.</div>`}
  </div>`;
}

function spanDetail(s) {
  const show = (label, v) => (v === undefined || v === null || v === "" ? "" : `<div class="label">${label}</div><pre>${esc(typeof v === "string" ? v : JSON.stringify(v, null, 2))}</pre>`);
  return `<div class="detail">
    <div class="label">${esc(KIND[s.kind] || s.kind)} · ${s.end ? ms(s.end - s.start) : "running"}</div>
    <div style="font-weight:600;margin:4px 0 10px">${esc(s.name)}</div>
    ${show("Service", s.service)}${show("Model", s.model)}${show("Via", s.via)}${show("Routed to", s.routed_to)}${show("Check", s.check)}
    ${show("Input", s.input)}${show("Tool calls requested", s.tool_calls)}${show("Output", s.output)}
    ${show("Tokens", s.tokens && s.tokens.total ? s.tokens : null)}${show("Error", s.error)}
  </div>`;
}

// ---------------- harness / evals ----------------

function quality(kind) {
  const isH = kind === "harness";
  const list = checks(kind);
  const byName = {};
  for (const c of list) { byName[c.name] = byName[c.name] || { pass: 0, total: 0 }; byName[c.name].total++; if (c.status === "ok") byName[c.name].pass++; }
  const status = `<div class="status"><span class="dot"></span>live · ${list.length} ${isH ? "harness" : "eval"} checks recorded</div>`;
  const cards = Object.entries(byName).map(([name, v]) => `<div class="check"><span class="label">${isH ? "harness" : "eval"}</span>
    <div class="n">${esc(name)}</div><div class="meter"><i style="width:${(v.pass / v.total) * 100}%"></i></div>
    <div class="note">${v.pass} of ${v.total} passed (${Math.round((v.pass / v.total) * 100)}%)</div></div>`).join("");
  const plan = isH
    ? [["Argument validation", "reject bad tool arguments before they reach MCP"], ["Confirm before checkout", "the orders agent asks before placing an order"],
       ["Prompt-injection guard", "product text cannot steer the agent"], ["Retries & timeouts", "around LLM and MCP calls"], ["Step & token budget", "stop runaway loops"]]
    : [["Routing accuracy", "golden set: did the router pick the right agent?"], ["Constraints met", "results respect budget / category"],
       ["Grounded answer", "LLM judge: reply only uses tool results"], ["Online scoring", "sample live turns and score them"]];
  return `
    <h1 class="title">${isH ? "Harness" : "Evals"} <small>— ${isH ? "guards around every turn" : "is the agent getting better?"}</small></h1>${status}
    <p class="lead">${isH
      ? "Harness steps run inside a turn (validation, confirmation, guards, budgets). Each one records a pass / fail check on the turn's trace, shows in the turn's timeline, and adds up here."
      : "Evals judge turns: offline against a golden set before a release, and online on live turns. Each result is a check on the turn's trace and adds up here."}</p>
    ${list.length ? `<div class="checks">${cards}</div>` : `<div class="checks">${plan.map(([n, s]) => `<div class="check" style="border-style:dashed"><span class="label">planned · week ${isH ? 2 : 3}</span><div class="n">${n}</div><div class="note">${s}</div></div>`).join("")}</div>`}
    <h4 class="section">How to show up here</h4>
    <pre class="code">${isH
      ? `# a LangGraph node / runnable tagged "harness" becomes a harness span
graph.add_node("guard", guard.with_config(tags=["harness"]))

# or record a pass / fail check from anywhere in the turn
from app.tracing import add_check
add_check(trace, "harness", "confirm before checkout", passed=True, detail="shopper said yes")`
      : `from app.tracing import add_check
add_check(trace, "eval", "routing accuracy", passed=(intent == expected))
add_check(trace, "eval", "grounded answer", passed=judge_score >= 4, detail=judge_reason)`}</pre>`;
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
