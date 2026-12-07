// Conversational storefront + a minimal MCP Apps host.
// The page itself is the conversation: the shopper asks, the agents answer with text and
// interactive cards (MCP Apps views in sandboxed iframes, JSON-RPC over postMessage).

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const AGENT_LABEL = { discovery: "Discovery agent", orders: "Cart & orders agent", support: "Support agent", general: "Assistant" };
const EXAMPLES = [
  "A gift for my brother who loves gaming, under $60",
  "Something to keep my phone safe",
  "A cozy book for a rainy weekend",
  "A chew toy for a puppy who destroys everything",
  "Where is my order?",
  "Can I return my oldest order?",
];
const CATEGORY_LOOK = {
  "Gaming": ["🎮", "Play night essentials"],
  "Electronics": ["🔌", "Gadgets & gear"],
  "Phones & Accessories": ["📱", "Cases, chargers, mounts"],
  "Sports & Outdoors": ["🏕️", "Get outside"],
  "Home & Kitchen": ["🏠", "Make it cozy"],
  "Fashion": ["👟", "Wear it well"],
  "Beauty": ["🧴", "Self-care picks"],
  "Toys": ["🧸", "Gifts for kids"],
  "Books": ["📚", "Something to read"],
  "Office": ["🖊️", "Desk upgrades"],
  "Appliances": ["🧺", "Little helpers at home"],
  "Arts & Crafts": ["🎨", "Make something"],
  "Automotive": ["🚗", "For the road"],
  "Baby": ["🍼", "For little ones"],
  "Grocery": ["🍫", "Snacks & pantry"],
  "Health & Household": ["💊", "Everyday care"],
  "Musical Instruments": ["🎸", "Play it loud"],
  "Pet Supplies": ["🐾", "Spoil your pet"],
  "Garden & Outdoor": ["🌿", "Grow & relax"],
  "Tools & Home Improvement": ["🛠️", "Fix it yourself"],
};
// Suggested next steps, based on the last thing the agents did.
const NEXT = {
  search_products: ["Compare the top two", "Show me cheaper options", "Add the best rated one to my cart"],
  compare_products: ["Add the better one to my cart", "Show me alternatives"],
  add_to_cart: ["Show my cart", "Keep shopping for something else"],
  view_cart: ["Place my order with cash on delivery", "What's the shipping cost?"],
  remove_from_cart: ["Show my cart"],
  checkout: ["Where is my new order?", "What's the return policy?"],
  list_orders: ["Track my latest order", "Can I return my oldest order?"],
  get_order_status: ["Show all my orders", "Can I return it once it arrives?"],
  check_return_eligibility: ["How do refunds work?", "Find something new"],
  get_store_policy: ["Show my orders", "Find something new"],
  general: ["A gift for a gamer under $60", "Show my orders"],
};
// Which step of the shopping journey a tool belongs to.
const STAGE = {
  search_products: "discover", get_product_details: "discover", compare_products: "discover",
  add_to_cart: "cart", view_cart: "cart", remove_from_cart: "cart", checkout: "orders",
  list_orders: "orders", get_order_status: "orders", check_return_eligibility: "returns", get_store_policy: "returns",
};

let sessionId = crypto.randomUUID();
let busy = false;
const reached = new Set();

// ---------------- store front ----------------

async function loadHome() {
  const data = await (await fetch("/api/home")).json();
  $("prompts").innerHTML = EXAMPLES.map((e) => `<button data-ask="${esc(e)}">${esc(e)}</button>`).join("");

  // "Shop by asking" bento: each tile rotates its top products and types example prompts.
  $("bento").innerHTML = data.campaigns.map((c, i) => `
    <article class="bt ${esc(c.theme)} ${esc(c.size)}" data-tile="${i}" tabindex="0">
      <div class="bt-top"><span class="bt-kicker">${esc(c.kicker)}</span><span class="bt-live">${c.products.length} top picks</span></div>
      <h3>${esc(c.title)}</h3>
      <div class="bt-stage">${c.products.map((p, j) => `<img class="${j === 0 ? "on" : ""}" src="${esc(p.image)}" alt="">`).join("")}</div>
      <div class="bt-product"><span class="bt-name">${esc(c.products[0]?.title || "")}</span><b class="bt-price">${c.products[0] ? "$" + c.products[0].price.toFixed(2) : ""}</b></div>
      <button class="bt-ask" aria-label="Ask the assistant"><span class="bt-spark">✦</span><span class="bt-typed"></span><span class="bt-caret"></span><span class="bt-go">→</span></button>
    </article>`).join("");
  startBento(data.campaigns);

  // Trending: two endless lanes moving in opposite directions (content doubled for a seamless loop).
  const tile = (p) => `
    <button class="tile" data-ask="Tell me more about &quot;${esc(p.title)}&quot; (id ${esc(p.id)})">
      <img src="${esc(p.image)}" alt="">
      <span><span class="t">${esc(p.title)}</span>
      <span class="m"><b>$${p.price.toFixed(2)}</b> ★ ${p.rating} · ${compact(p.rating_count)}</span></span>
    </button>`;
  const half = Math.ceil(data.trending.length / 2);
  const a = data.trending.slice(0, half).map(tile).join("");
  const b = data.trending.slice(half).map(tile).join("");
  $("laneA").innerHTML = a + a;
  $("laneB").innerHTML = b + b;
  refreshCart();
}

const compact = (n) => (n >= 1000 ? (n / 1000).toFixed(n >= 10000 ? 0 : 1) + "k" : String(n || 0));

// Each tile: product images cross-fade every few seconds, and the prompt bubble types out examples.
function startBento(campaigns) {
  campaigns.forEach((c, i) => {
    const tile = document.querySelector(`.bt[data-tile="${i}"]`);
    const imgs = tile.querySelectorAll(".bt-stage img");
    let shown = 0;
    setTimeout(() => setInterval(() => {
      if (tile.matches(":hover") || !c.products.length) return;
      imgs[shown].classList.remove("on");
      shown = (shown + 1) % imgs.length;
      imgs[shown].classList.add("on");
      tile.querySelector(".bt-name").textContent = c.products[shown].title;
      tile.querySelector(".bt-price").textContent = "$" + c.products[shown].price.toFixed(2);
    }, 3200), i * 700);

    const typed = tile.querySelector(".bt-typed");
    let p = 0, n = 0, wait = 0;
    setInterval(() => {
      const text = c.prompts[p];
      if (wait > 0) { wait--; return; }
      if (n <= text.length) { typed.textContent = text.slice(0, n++); if (n > text.length) wait = 40; }
      else { p = (p + 1) % c.prompts.length; n = 0; }
    }, 45);
    tile.onclick = () => send(c.prompts[p]);
    tile.onkeydown = (e) => { if (e.key === "Enter") send(c.prompts[p]); };
  });
}

async function refreshCart() {
  const c = await (await fetch("/api/cart")).json();
  const n = c.items.reduce((sum, i) => sum + i.quantity, 0);
  const badge = $("cartCount");
  if (badge.textContent !== String(n)) {
    badge.classList.add("bump");
    setTimeout(() => badge.classList.remove("bump"), 250);
  }
  badge.textContent = n;
}

function setMode(session) {
  document.body.classList.toggle("session", session);
  document.body.classList.toggle("landing", !session);
  if (!session) $("composerSlot").appendChild($("composer"));
  else document.body.appendChild($("composer"));
}

// Top tabs double as a journey indicator: a check once the shopper has been there.
function markJourney(tools, intent) {
  let now = null;
  for (const t of tools) if (STAGE[t]) { reached.add(STAGE[t]); now = STAGE[t]; }
  if (!now && intent === "support") { reached.add("returns"); now = "returns"; }
  document.querySelectorAll("#journey [data-tab]").forEach((el) => {
    el.classList.toggle("done", reached.has(el.dataset.tab));
  });
}

document.addEventListener("click", (e) => {
  const ask = e.target.closest("[data-ask]");
  if (ask) send(ask.dataset.ask);
});
$("homeBtn").onclick = () => { closeView(); setMode(false); };
$("composer").onsubmit = (e) => { e.preventDefault(); send($("input").value); $("input").value = ""; };
$("journey").onclick = (e) => { const t = e.target.closest("[data-tab]"); if (t) openView(t.dataset.tab); };
$("cartBtn").onclick = () => openView("cart");
$("viewClose").onclick = closeView;
$("scrim").onclick = closeView;
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeView(); });

// ---------------- views: cart, orders, returns (no LLM) ----------------
// These read the store through the same MCP tools and cards the agent uses, called directly
// by the page. Only conversation goes to the agents.

const VIEW = {
  cart: { title: "Your cart", tool: "view_cart", card: "ui://commerce/cart.html" },
  orders: { title: "Your orders", tool: "list_orders", card: "ui://commerce/orders.html" },
  returns: { title: "Returns" },
};

function setTab(tab) {
  document.querySelectorAll("#journey [data-tab]").forEach((el) => el.classList.toggle("now", el.dataset.tab === tab));
}

async function openView(tab) {
  if (tab === "discover") {
    closeView();
    setMode(document.querySelector("#thread .turn") !== null);
    if (!document.body.classList.contains("session")) window.scrollTo({ top: 0, behavior: "smooth" });
    return;
  }
  const v = VIEW[tab];
  setTab(tab);
  $("viewTitle").textContent = v.title;
  $("viewBody").innerHTML = `<div class="view-loading">Loading…</div>`;
  document.body.classList.add("viewing");
  if (v.tool) {
    const res = await fetch("/api/tools/call", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: v.tool, arguments: {} }) });
    const result = await res.json();
    $("viewBody").innerHTML = "";
    await renderCard($("viewBody"), { tool: v.tool, resourceUri: v.card, arguments: {}, result }, res.headers.get("X-Trace-Id"));
    $("viewBody").insertAdjacentHTML("beforeend", tab === "cart"
      ? `<p class="view-note">Placing the order goes through the assistant, so it can confirm with you first.</p>`
      : `<p class="view-note">Tracking is instant (no AI call). Return questions go to the support agent.</p>`);
  } else {
    renderReturns(await (await fetch("/api/returns")).json());
  }
}

function closeView() {
  document.body.classList.remove("viewing");
  setTab(null);
}

function renderReturns(r) {
  const order = (o) => `
    <div class="rt-order">
      <div class="rt-head"><b>${esc(o.order_id)}</b><span>delivered ${esc(o.delivered_on)}</span></div>
      ${o.items.map((it) => `<div class="rt-item"><span class="rt-dot ${it.eligible ? "yes" : "no"}"></span>
        <div><div class="rt-t">${esc(it.product)}</div><div class="rt-s">${it.eligible ? `Returnable until ${esc(it.return_by)}` : esc(it.reason)}</div></div></div>`).join("")}
      ${o.items.some((it) => it.eligible) ? `<button class="rt-btn" data-ask="I want to return items from order ${esc(o.order_id)}">Start a return with support →</button>` : ""}
    </div>`;
  $("viewBody").innerHTML = `
    <div class="rt-policy">
      <div><b>30 days</b><span>most items</span></div><div><b>15 days</b><span>fashion</span></div><div><b>5–7 days</b><span>refund after pickup</span></div>
    </div>
    ${r.orders.length ? r.orders.map(order).join("") : `<div class="view-empty">No delivered orders yet.</div>`}
    ${r.pending.length ? `<div class="rt-pending">Not delivered yet: ${r.pending.map((p) => `${esc(p.id)} (${esc(p.status.toLowerCase())})`).join(", ")}. You can return items once they arrive.</div>` : ""}
    <p class="view-note">${esc(r.policy.returns)}</p>`;
}

// ---------------- conversation ----------------

const formatText = (t) => esc(t).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\n/g, "<br>");

// While the agents work, follow the request's trace and show what is happening.
function describe(span) {
  if (span.kind === "orchestrator") return span.end ? `Routed to the ${AGENT_LABEL[span.routed_to] || span.routed_to}` : "Understanding what you need";
  if (span.kind === "agent") return `${AGENT_LABEL[span.name] || span.name} is on it`;
  if (span.kind === "tool") return `Using ${span.name.replace(/_/g, " ")}`;
  if (span.kind === "ui") return "Preparing cards";
  if (span.kind === "harness") return span.name;
  return null;
}

function followTrace(traceId, box, started) {
  let stop = false;
  const tick = async () => {
    if (stop) return;
    try {
      const res = await fetch(`/api/traces/${traceId}`);
      if (res.ok) {
        const t = await res.json();
        const steps = t.spans.map((s) => ({ text: describe(s), running: !s.end })).filter((s) => s.text);
        const last = steps.length ? steps[steps.length - 1] : null;
        if (last && !last.running && t.status === "running") steps.push({ text: "Writing the answer", running: true });
        // Only add new lines (re-rendering would restart their animation).
        const list = box.querySelector(".steps");
        steps.forEach((s, i) => {
          let el = list.children[i];
          if (!el) { el = document.createElement("div"); list.appendChild(el); }
          if (el.textContent !== s.text) el.textContent = s.text;
          el.className = `step ${i === steps.length - 1 ? "now" : ""}`;
        });
        while (list.children.length > steps.length) list.lastChild.remove();
      }
    } catch { /* keep waiting */ }
    box.querySelector(".timer").textContent = `${Math.round((Date.now() - started) / 1000)}s`;
    setTimeout(tick, 600);
  };
  box.innerHTML = `<div class="steps"><div class="step now">Understanding what you need</div></div><div class="timer">0s</div>`;
  tick();
  return () => { stop = true; };
}

async function send(text) {
  text = (text || "").trim();
  if (!text || busy) return;
  closeView();
  busy = true;
  $("send").disabled = true;
  setMode(true);

  const turn = document.createElement("article");
  turn.className = "turn";
  turn.innerHTML = `<h2 class="q">${esc(text)}</h2><div class="live"></div>`;
  $("thread").appendChild(turn);
  turn.scrollIntoView({ behavior: "smooth", block: "start" });

  const started = Date.now();
  const traceId = crypto.randomUUID().replace(/-/g, "");
  const stopFollowing = followTrace(traceId, turn.querySelector(".live"), started);
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sessionId, message: text, trace_id: traceId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || res.statusText);
    stopFollowing();
    const secs = ((Date.now() - started) / 1000).toFixed(1);
    const tools = data.steps.map((s) => `<span class="tool">${esc(s)}</span>`).join(" ");
    const lastTool = data.steps[data.steps.length - 1];
    // A write (cart change, checkout) waits for the shopper's yes: the harness paused the agent.
    const next = data.confirm ? ["Yes, go ahead", "No, cancel"] : NEXT[lastTool] || NEXT[data.intent === "general" ? "general" : ""] || [];
    const plan = data.plan && data.plan.length ? data.plan : [data.intent];
    const agents = plan.map((a) => `<span class="agent ${esc(a)}">${esc(AGENT_LABEL[a] || a)}</span>`).join(" → ");
    turn.innerHTML = `
      <h2 class="q">${esc(text)}</h2>
      <div class="agentline">${agents}${tools}${data.cost ? `<span>· ~$${data.cost.toFixed(3)}</span>` : ""}
        <span>· ${secs}s</span> <a href="/trace#${esc(data.trace_id)}" target="_blank" rel="noopener">trace</a></div>
      ${data.reply ? `<div class="answer">${formatText(data.reply)}</div>` : ""}
      <div class="cards"></div>
      <div class="next ${data.confirm ? "confirm" : ""}">${next.map((n) => `<button data-ask="${esc(n)}">${esc(n)}</button>`).join("")}</div>`;
    for (const card of data.ui) await renderCard(turn.querySelector(".cards"), card, data.trace_id);
    markJourney(data.steps, data.intent);
    refreshCart();
  } catch (err) {
    stopFollowing();
    turn.classList.add("error");
    turn.innerHTML = `<h2 class="q">${esc(text)}</h2><div class="answer">Sorry, something went wrong: ${esc(err.message)}</div>`;
  } finally {
    busy = false;
    $("send").disabled = false;
    $("input").focus();
  }
}

// ---------------- MCP Apps host ----------------

const resourceCache = new Map();

async function getResource(uri) {
  if (!resourceCache.has(uri)) {
    resourceCache.set(uri, fetch(`/api/ui-resource?uri=${encodeURIComponent(uri)}`).then((r) => r.json()));
  }
  return resourceCache.get(uri);
}

// Enforce the resource's declared CSP (the spec asks hosts to; default is to allow nothing external).
function withCsp(html, csp = {}) {
  const imgs = (csp.resourceDomains || []).join(" ");
  const connect = (csp.connectDomains || []).join(" ") || "'none'";
  const policy = `default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: ${imgs}; font-src ${imgs || "'none'"}; connect-src ${connect}`;
  return html.replace(/<head>/i, `<head><meta http-equiv="Content-Security-Policy" content="${policy}">`);
}

// Tell the trace what the page did with a card (timed here, in the browser). Best effort.
function uiEvent(traceId, event) {
  if (!traceId) return;
  fetch(`/api/traces/${traceId}/ui`, { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(event) }).catch(() => {});
}

// Render one MCP App: read its ui:// resource, load it into a sandboxed iframe, do the
// ui/initialize handshake, hand it the tool input + result, and serve its requests.
// traceId is the turn that produced the card; each phase is reported to that turn's trace.
async function renderCard(container, card, traceId) {
  const file = card.resourceUri.split("/").pop();
  const t = { start: Date.now() };
  const cached = resourceCache.has(card.resourceUri);
  const resource = await getResource(card.resourceUri);
  t.read = Date.now();
  const iframe = document.createElement("iframe");
  iframe.setAttribute("sandbox", "allow-scripts"); // no same-origin: the view cannot touch this page
  iframe.srcdoc = withCsp(resource.html, resource.meta?.ui?.csp);
  container.appendChild(iframe);

  const reply = (id, result) => iframe.contentWindow.postMessage({ jsonrpc: "2.0", id, result }, "*");
  const fail = (id, message) => iframe.contentWindow.postMessage({ jsonrpc: "2.0", id, error: { code: -32000, message } }, "*");
  const notify = (method, params) => iframe.contentWindow.postMessage({ jsonrpc: "2.0", method, params }, "*");
  const report = (height) => uiEvent(traceId, {
    name: `MCP App rendered · ${file}`, start: t.start, end: t.shown,
    detail: { resourceUri: card.resourceUri, tool: card.tool, arguments: card.arguments },
    steps: [
      { name: `resources/read ${card.resourceUri}${cached ? " (already loaded)" : ""}`, start: t.start, end: t.read,
        detail: cached ? "HTML reused from an earlier card" : `${resource.html.length.toLocaleString()} bytes of HTML · CSP ${JSON.stringify(resource.meta?.ui?.csp || {})}` },
      { name: "sandboxed iframe · ui/initialize handshake", start: t.read, end: t.init || t.read,
        detail: "view → host: ui/initialize · host → view: theme, display mode, capabilities (serverTools, openLinks)" },
      { name: "host → view: tool-input + tool-result", start: t.init || t.read, end: t.data || t.read,
        detail: `${card.tool || "tool"} result handed to the card (the card data is never sent to the LLM)` },
      { name: `view laid out · ${height}px tall`, start: t.data || t.read, end: t.shown, detail: "ui/notifications/size-changed" },
    ],
  });

  window.addEventListener("message", async (event) => {
    if (event.source !== iframe.contentWindow) return;
    const msg = event.data || {};
    switch (msg.method) {
      case "ui/initialize":
        t.init = Date.now();
        return reply(msg.id, {
          protocolVersion: "2026-01-26",
          hostInfo: { name: "RiseUp Store", version: "0.2.0" },
          hostCapabilities: { serverTools: {}, openLinks: {} },
          hostContext: { theme: "light", displayMode: "inline", locale: navigator.language, platform: "web" },
        });
      case "ui/notifications/initialized":
        notify("ui/notifications/tool-input", { arguments: card.arguments });
        notify("ui/notifications/tool-result", card.result);
        t.data = Date.now();
        return;
      case "ui/notifications/size-changed":
        iframe.style.height = `${Math.min(msg.params.height, 1400)}px`;
        if (!t.shown && t.data) { t.shown = Date.now(); report(msg.params.height); }
        return;
      case "tools/call": {
        const res = await fetch("/api/tools/call", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...msg.params, trace_id: traceId }),
        });
        const data = await res.json();
        refreshCart();
        if (msg.params?.name && STAGE[msg.params.name]) markJourney([msg.params.name]);
        return res.ok ? reply(msg.id, data) : fail(msg.id, data.detail || "Tool call failed");
      }
      case "ui/message": {
        const content = Array.isArray(msg.params.content) ? msg.params.content : [msg.params.content];
        const text = content.filter((c) => c && c.type === "text").map((c) => c.text).join("\n");
        reply(msg.id, {});
        uiEvent(traceId, { name: `Card button → ui/message: “${text}”`, start: Date.now(), end: Date.now(),
          detail: { card: file, message: text, note: "the card asks the host to send this as the shopper's next chat message" } });
        return send(text);
      }
      case "ui/open-link":
        window.open(msg.params.url, "_blank", "noopener");
        return reply(msg.id, {});
      default:
        if (msg.id !== undefined && msg.method) fail(msg.id, `Unsupported method ${msg.method}`);
    }
  });
}

setMode(false);
loadHome();
