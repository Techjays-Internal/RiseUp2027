// Spice Cloud Kitchen frontend: vanilla JS, hash routing, polling for live views.
const $ = (s, root = document) => root.querySelector(s);
const h = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const rs = (n) => "Rs " + Math.round(n).toLocaleString("en-IN");
const minsSince = (iso) => Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000));
const store = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { v == null ? sessionStorage.removeItem(k) : sessionStorage.setItem(k, v); } catch {} },
};

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => (t.hidden = true), 2600);
}

// Safe Markdown: escape everything first, then allow headings, lists, bold, code, tables. No links or images.
function md(src) {
  const esc = (s) => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const inline = (s) => esc(s)
    .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
    .replace(/\[([^\]]+)\]\((?:[^)]*)\)/g, "$1")
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/\[(R\d+)\]/g, '<span class="cite">$1</span>')
    .replace(/(^|[\s(])#(\d+)\b/g, '$1<span class="cite">#$2</span>');
  const out = []; let list = null, table = null;
  const close = () => {
    if (list) { out.push(`</${list}>`); list = null; }
    if (table) { out.push("</tbody></table>"); table = null; }
  };
  for (const raw of src.split(/\r?\n/)) {
    const line = raw.trimEnd();
    let m;
    if (/^\s*\|.*\|\s*$/.test(line)) {
      if (/^\s*\|[\s:|-]+\|\s*$/.test(line)) continue;
      const cells = line.trim().slice(1, -1).split("|").map((c) => inline(c.trim()));
      if (!table) { close(); table = true; out.push('<table class="mdt"><tbody>'); out.push("<tr>" + cells.map((c) => `<th>${c}</th>`).join("") + "</tr>"); }
      else out.push("<tr>" + cells.map((c) => `<td>${c}</td>`).join("") + "</tr>");
      continue;
    }
    if (table) close();
    if ((m = line.match(/^(#{1,4})\s+(.*)/))) { close(); out.push(`<h3>${inline(m[2])}</h3>`); }
    else if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) { close(); out.push("<hr>"); }
    else if ((m = line.match(/^\s*[-*•]\s+(.*)/))) { if (list !== "ul") { close(); list = "ul"; out.push("<ul>"); } out.push(`<li>${inline(m[1])}</li>`); }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { if (list !== "ol") { close(); list = "ol"; out.push("<ol>"); } out.push(`<li>${inline(m[1])}</li>`); }
    else if (!line.trim()) close();
    else { close(); out.push(`<p>${inline(line)}</p>`); }
  }
  close();
  const div = h("div", "md"); div.innerHTML = out.join(""); return div;
}

function typing() { const t = h("div", "typing"); t.append(h("i"), h("i"), h("i")); return t; }

// ---------------- routing ----------------
const views = ["order", "kitchen", "delivery", "reviews"];
let timers = [];
function route() {
  const v = views.includes(location.hash.slice(1)) ? location.hash.slice(1) : "order";
  views.forEach((x) => ($(`#view-${x}`).hidden = x !== v));
  document.querySelectorAll(".tabs a").forEach((a) => a.classList.toggle("active", a.dataset.view === v));
  timers.forEach(clearInterval); timers = [];
  const every = (fn, ms) => { fn(); timers.push(setInterval(fn, ms)); };
  if (v === "kitchen") every(loadKitchen, 3000);
  if (v === "delivery") every(loadDelivery, 3000);
  if (v === "reviews") { loadReviews(); loadActions(); }
}
window.addEventListener("hashchange", route);

async function loadSummary() {
  try {
    const s = await api("/api/summary");
    const set = (id, n) => { const b = $(id); b.textContent = n; b.hidden = !n; };
    set("#b-kitchen", s.in_kitchen); set("#b-delivery", s.on_road);
    const st = $("#ai-status"); st.className = "ai-status " + (s.ai_online ? "on" : "off");
    st.lastChild.textContent = s.ai_online ? "AI online" : "AI offline";
  } catch { $("#ai-status").className = "ai-status off"; }
}

// ---------------- order ----------------
let menu = [], menuCat = "All", sessionId = store.get("sid"), chatLog = [], cart = [], trackedOrder = null, busy = false;
const allergensOf = (name) => (menu.find((m) => m.name === name)?.allergens || "").split(",").map((s) => s.trim()).filter(Boolean);

function renderMessages(extra) {
  const box = $("#messages"); box.replaceChildren();
  for (const m of chatLog) box.append(h("div", "msg " + m.role, m.text));
  if (extra) box.append(extra);
  box.scrollTop = box.scrollHeight;
  $("#suggestions").hidden = chatLog.some((m) => m.role === "me");
}

function renderCart() {
  const box = $("#cart-lines"); box.replaceChildren();
  if (!cart.length) { box.append(h("p", "empty", "Nothing yet. Tell the waiter what you'd like, or tap + on a dish.")); return; }
  for (const i of cart) {
    const row = h("div", "line"); const left = h("span");
    left.append(h("span", "q", `${i.qty}×`), document.createTextNode(i.name));
    row.append(left, h("span", "num", rs(i.price * i.qty))); box.append(row);
  }
  const t = h("div", "total"); t.append(h("span", null, "Total"), h("span", "num", rs(cart.reduce((s, i) => s + i.price * i.qty, 0))));
  box.append(t);
}

function renderMenu() {
  const cats = ["All", ...new Set(menu.map((m) => m.category))];
  const chips = $("#menu-cats"); chips.replaceChildren();
  for (const c of cats) {
    const b = h("button", "chip" + (c === menuCat ? " on" : ""), c); b.type = "button";
    b.onclick = () => { menuCat = c; renderMenu(); }; chips.append(b);
  }
  const list = $("#menu-list"); list.replaceChildren();
  for (const m of menu.filter((m) => menuCat === "All" || m.category === menuCat)) {
    const row = h("div", "dish");
    const info = h("div"); info.append(h("span", null, m.name), h("small", null, m.allergens ? `Contains ${m.allergens}` : "No common allergens"));
    const add = h("button", "add", "+"); add.type = "button"; add.title = `Ask the AI to add ${m.name}`;
    add.onclick = () => send(`Add 1 ${m.name}`);
    row.append(h("span", "vegdot" + (m.veg ? "" : " nv")), info, h("span", "num", rs(m.price)), add);
    list.append(row);
  }
}

async function send(text) {
  text = text.trim(); if (!text || busy) return;
  busy = true; $("#chat-input").value = ""; $("#composer button").disabled = true;
  chatLog.push({ role: "me", text });
  const t = typing(); t.classList.add("msg", "ai"); renderMessages(t);
  try {
    const r = await api("/api/chat", { method: "POST", body: { session_id: sessionId, message: text } });
    sessionId = r.session_id; store.set("sid", sessionId);
    chatLog.push({ role: "ai", text: r.reply });
    cart = r.cart;
    if (r.order_id) { chatLog.push({ role: "placed", text: `Order #${r.order_id} sent to the kitchen` }); trackOrder(r.order_id); }
  } catch (e) { chatLog.push({ role: "err", text: e.message }); }
  busy = false; $("#composer button").disabled = false;
  renderMessages(); renderCart(); loadSummary(); $("#chat-input").focus();
}

function stepBar(labels, current, allDone) {
  const s = h("div", "steps");
  labels.forEach((l, i) => { const st = h("div", "step" + (allDone || i < current ? " done" : i === current ? " now" : "")); st.append(h("i"), h("span", null, l)); s.append(st); });
  return s;
}

let trackTimer = null;
function trackOrder(id) { trackedOrder = id; store.set("order", id); clearInterval(trackTimer); pollOrder(); trackTimer = setInterval(pollOrder, 3000); }
async function pollOrder() {
  if (!trackedOrder) return;
  let o; try { o = await api(`/api/orders/${trackedOrder}`); } catch { return; }
  const d = o.delivery, box = $("#tracker"); box.hidden = false; box.replaceChildren();
  const top = h("div", "tracker-top"); top.append(h("h3", null, `Order #${o.id}`), h("span", "sub", `${o.zone} · ${rs(o.total)}`));
  let cur = 0, label;
  if (o.status === "placed") { cur = 0; label = "The AI is writing the kitchen ticket…"; }
  else if (o.status === "preparing") { cur = 1; label = "The kitchen is cooking your food."; }
  else if (o.status !== "delivered") { cur = 2; label = d?.status === "picked_up" ? `${d.rider} picked up your order and is on the way.` : `${d?.rider || "A rider"} is heading to the kitchen.`; }
  const done = o.status === "delivered";
  if (done) label = `Delivered in ${d.actual_minutes} min (promised ${d.promised_minutes}).`;
  box.append(top, stepBar(["Placed", "Preparing", "On the way", "Delivered"], cur, done), h("p", "sub", label));
  if (d?.delay_note === "writing") box.append(h("div", "sms", "The AI is writing you an apology…"));
  else if (d?.delay_note && d.delay_note !== "late") { const s = h("div", "sms"); s.append(h("b", null, "SMS from the kitchen"), document.createTextNode(d.delay_note)); box.append(s); }
  if (done && d.delay_note !== "writing") clearInterval(trackTimer);
}

function newChat() {
  sessionId = null; store.set("sid", null); store.set("order", null); trackedOrder = null; clearInterval(trackTimer);
  chatLog = [{ role: "ai", text: "Hi! Welcome to Spice Cloud Kitchen. What are you in the mood for today?" }];
  cart = []; $("#tracker").hidden = true; renderMessages(); renderCart();
}

$("#composer").addEventListener("submit", (e) => { e.preventDefault(); send($("#chat-input").value); });
$("#new-chat").onclick = newChat;
document.querySelectorAll("#suggestions button").forEach((b) => (b.onclick = () => send(b.textContent)));

// ---------------- kitchen ----------------
let kitchenSig = "";
async function loadKitchen() {
  let orders; try { orders = await api("/api/kitchen"); } catch { return; }
  const sig = JSON.stringify(orders.map((o) => [o.id, o.status, !!o.prep_ticket, minsSince(o.created_at)]));
  if (sig === kitchenSig) return; kitchenSig = sig;
  const board = $("#board"); board.replaceChildren();
  if (!orders.length) { board.append(h("div", "empty", "No tickets on the pass. Place an order on the Order tab and it lands here.")); return; }
  for (const o of orders) {
    const age = minsSince(o.created_at);
    const t = h("article", "ticket" + (age > 20 ? " late" : ""));
    const head = h("div", "ticket-head"); head.append(h("b", null, `#${o.id}`), h("span", "timer", `${age} min`));
    const meta = h("div", "meta", `${o.created_at.slice(11, 16)} · ${o.customer} · ${o.zone} · via ${o.channel}`);
    const ul = h("ul");
    for (const i of o.items) { const li = h("li"); li.append(h("b", null, `${i.qty}×`), document.createTextNode(i.name)); ul.append(li); }
    const al = [...new Set(o.items.flatMap((i) => allergensOf(i.name)))];
    const alBox = h("div", "allergens"); al.forEach((a) => alBox.append(h("span", null, a)));
    const ai = h("div", "ai-ticket"); ai.append(h("span", "label", "AI PREP TICKET"));
    if (o.prep_ticket) ai.append(document.createTextNode(o.prep_ticket));
    else ai.append(h("div", "shimmer"), h("div", "shimmer"), h("div", "shimmer s"));
    t.append(head, meta, ul);
    if (al.length) t.append(alBox);
    if (o.notes) t.append(h("div", "meta", `Customer note: ${o.notes}`));
    t.append(ai);
    const btn = h("button", "primary saffron", "Mark ready for pickup"); btn.type = "button";
    btn.onclick = async () => { btn.disabled = true; await api(`/api/kitchen/${o.id}/done`, { method: "POST" }); toast(`#${o.id} handed to a rider`); kitchenSig = ""; loadKitchen(); loadSummary(); };
    t.append(btn); board.append(t);
  }
}

// ---------------- delivery ----------------
let deliverySig = "";
async function loadDelivery() {
  let d; try { d = await api("/api/deliveries"); } catch { return; }
  const sig = JSON.stringify(d); if (sig === deliverySig) return; deliverySig = sig;
  const zones = $("#zones"); zones.replaceChildren();
  for (const z of d.zones) {
    const bad = z.pct_late >= 30;
    const c = h("div", "zone" + (bad ? " bad" : ""));
    const big = h("div", "big", String(z.avg_min)); big.append(h("small", null, "min avg"));
    const bar = h("div", "bar"); const fill = h("i"); fill.style.width = Math.min(100, (z.avg_min / 70) * 100) + "%"; bar.append(fill);
    c.append(h("div", "name", z.zone), big, bar, h("div", "late", `${z.pct_late}% late · ${z.n} deliveries`));
    zones.append(c);
  }
  const act = $("#active"); act.replaceChildren();
  if (!d.active.length) act.append(h("div", "empty", "No riders out. Mark a ticket ready in the Kitchen."));
  for (const r of d.active) {
    const row = h("div", "run");
    const who = h("div", "who"); who.append(h("b", null, `#${r.order_id} · ${r.customer}`), h("small", null, `${r.zone} · rider ${r.rider} · promised ${r.promised_minutes} min`));
    const cur = r.status === "assigned" ? 0 : 1;
    const btn = h("button", "primary", r.status === "assigned" ? "Rider picked up" : "Mark delivered"); btn.type = "button";
    btn.onclick = async () => { btn.disabled = true; const res = await api(`/api/deliveries/${r.order_id}/advance`, { method: "POST" }); toast(res.status === "delivered" ? `#${r.order_id} delivered` : `${r.rider} picked up #${r.order_id}`); deliverySig = ""; loadDelivery(); loadSummary(); };
    row.append(h("div", "rider", r.rider[0]), who, stepBar(["Assigned", "Picked up", "Delivered"], cur, false), btn);
    act.append(row);
  }
  const rec = $("#recent"); rec.replaceChildren();
  for (const r of d.recent) {
    const late = r.actual_minutes > r.promised_minutes;
    const row = h("div", "done-row");
    const mid = h("div"); mid.append(h("b", null, `#${r.order_id} · ${r.customer}`), h("div", "sub", `${r.zone} · ${r.rider} · ${r.actual_minutes} min (promised ${r.promised_minutes})`));
    if (r.delay_note === "writing") mid.append(h("div", "sms", "The AI is writing the customer an apology…"));
    else if (r.delay_note && r.delay_note !== "late") { const s = h("div", "sms"); s.append(h("b", null, "AI message sent to customer"), document.createTextNode(r.delay_note)); mid.append(s); }
    mid.append(orderDetails(r));
    row.append(h("div", "rider", r.rider[0]), mid, h("span", "pill " + (late ? "late" : "ok"), late ? `+${r.actual_minutes - r.promised_minutes} min late` : "On time"));
    rec.append(row);
  }
}

const openDetails = new Set();   // keep dropdowns open across the 3s refresh
const clock = (iso) => (iso ? new Date(iso).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : "–");
function orderDetails(r) {
  const d = h("details", "order-details"); d.open = openDetails.has(r.order_id);
  d.ontoggle = () => (d.open ? openDetails.add(r.order_id) : openDetails.delete(r.order_id));
  d.append(h("summary", null, "Order details"));
  let items = []; try { items = JSON.parse(r.items); } catch {}
  const ul = h("ul", "od-items");
  for (const i of items) { const li = h("li"); li.append(h("span", null, `${i.qty} × ${i.name}`), h("span", null, rs(i.price * i.qty))); ul.append(li); }
  const tot = h("li", "od-total"); tot.append(h("span", null, "Total"), h("span", null, rs(r.total))); ul.append(tot);
  const facts = h("dl", "od-facts");
  for (const [k, v] of [["Phone", r.phone], ["Address", r.address],["Ordered via", r.channel], ["Placed", clock(r.created_at)], ["Ready", clock(r.ready_at)],
                        ["Picked up", clock(r.picked_up_at)], ["Delivered", clock(r.delivered_at)], ["Note", r.notes]]) {
    if (v) facts.append(h("dt", null, k), h("dd", null, v));
  }
  d.append(ul, facts);
  for (const v of r.reviews || []) {
    const c = h("div", "od-review" + (v.rating <= 2 ? " bad" : ""));
    c.append(h("b", null, `${v.rating <= 2 ? "Complaint" : "Review"} · ${v.platform} · ${"★".repeat(v.rating)} · ${clock(v.created_at)}`), document.createTextNode(v.text));
    d.append(c);
  }
  return d;
}

// ---------------- reviews ----------------
let reviewData = null, feedFilter = "All";
async function loadReviews() {
  try { reviewData = await api("/api/reviews"); } catch { return; }
  const r = reviewData;
  const kpis = $("#kpis"); kpis.replaceChildren();
  [["Reviews", r.total], ["Average rating", r.avg.toFixed(2) + "★"], ["Negative (≤2★)", r.negative, true], ["Platforms", r.by_platform.length]]
    .forEach(([l, v, alert]) => { const k = h("div", "kpi" + (alert ? " alert" : "")); k.append(h("span", "label", l), h("span", "value", String(v))); kpis.append(k); });
  const hp = $("#chart-platform"); hp.replaceChildren();
  for (const p of r.by_platform) {
    const row = h("div", "hbar"); const tr = h("div", "track"); const f = h("i"); tr.append(f);
    row.append(h("span", null, p.platform), tr, h("span", "v", p.avg.toFixed(2))); hp.append(row);
    requestAnimationFrame(() => (f.style.width = (p.avg / 5) * 100 + "%"));
  }
  const vd = $("#chart-days"); vd.replaceChildren();
  const max = Math.max(1, ...r.negatives_per_day.map((d) => d.n));
  for (const d of r.negatives_per_day) {
    const col = h("div", "vbar"); const bar = h("i"); bar.append(h("span", null, d.n || ""));
    col.append(bar, h("small", null, d.day.slice(8) + "/" + d.day.slice(5, 7))); vd.append(col);
    requestAnimationFrame(() => (bar.style.height = (d.n / max) * 100 + "%"));
  }
  const fl = $("#feed-filters"); fl.replaceChildren();
  for (const f of ["All", "Negative", ...r.by_platform.map((p) => p.platform)]) {
    const b = h("button", "chip" + (f === feedFilter ? " on" : ""), f); b.type = "button";
    b.onclick = () => { feedFilter = f; loadReviewsFeed(); fl.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c === b)); };
    fl.append(b);
  }
  loadReviewsFeed();
}

function loadReviewsFeed() {
  const feed = $("#feed"); feed.replaceChildren();
  const list = reviewData.reviews.filter((x) => feedFilter === "All" || (feedFilter === "Negative" ? x.rating <= 2 : x.platform === feedFilter));
  for (const x of list.slice(0, 60)) {
    const c = h("article", "review" + (x.rating <= 2 ? " neg" : ""));
    const top = h("div", "review-top"); const stars = h("span", "stars", "★".repeat(x.rating)); stars.append(h("span", null, "★".repeat(5 - x.rating)));
    top.append(h("span", "plat p-" + x.platform.replace(/\W/g, ""), x.platform), stars);
    c.append(top, h("p", null, x.text), h("small", null, `R${x.id} · order #${x.order_id} · ${x.created_at.slice(0, 10)}`));
    feed.append(c);
  }
}

async function loadActions() {
  const box = $("#actions"); let items;
  try { items = await api("/api/action-items"); } catch { return; }
  box.replaceChildren();
  if (!items.length) { box.append(h("p", "sub", "None yet. The AI creates these when it recommends a fix.")); return; }
  for (const a of items) { const row = h("div", "action"); row.append(h("b", null, a.title), h("small", null, `${a.owner} · ${a.status}`)); box.append(row); }
}

let analystBusy = false;
async function askAnalyst(message) {
  if (analystBusy) return; analystBusy = true;
  const rep = $("#report"); $(".empty", rep)?.remove();
  rep.append(h("div", "q-bubble", message || "Generate the full review report"));
  const th = h("div", "thinking"); const secs = h("span", null, "Reading reviews and checking order data… 0s"); th.append(typing(), secs); rep.append(th);
  rep.scrollTop = rep.scrollHeight;
  const start = Date.now(); const tick = setInterval(() => (secs.textContent = `Reading reviews and checking order data… ${Math.round((Date.now() - start) / 1000)}s`), 1000);
  $("#ask-form button").disabled = true;
  try { const r = await api("/api/reviews/ask", { method: "POST", body: { message } }); th.replaceWith(md(r.reply)); loadActions(); }
  catch (e) { th.replaceWith(h("div", "msg err", e.message)); }
  clearInterval(tick); analystBusy = false; $("#ask-form button").disabled = false;
}
$("#gen-report").onclick = () => askAnalyst(null);
$("#ask-form").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#ask-input").value.trim(); if (v) { $("#ask-input").value = ""; askAnalyst(v); } });

// ---------------- boot ----------------
(async function boot() {
  newChat();
  const saved = store.get("order");
  if (saved) trackOrder(Number(saved));
  try { menu = await api("/api/menu"); renderMenu(); } catch (e) { toast("Couldn't load the menu: " + e.message); }
  route(); loadSummary(); setInterval(loadSummary, 5000);
})();
