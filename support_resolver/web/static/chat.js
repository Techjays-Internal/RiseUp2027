// Chat page: the message log, the live event stream, the composer and the trace drawer.
// Also serves /admin/sessions/{sid} in read-only mode (no composer, admin endpoints, polling).
(function () {
  const parts = location.pathname.split("/");
  const sid = parts[parts.length - 1];
  const readonly = location.pathname.startsWith("/admin/sessions/") || location.search.includes("readonly=1");
  const sessionUrl = (readonly ? "/api/admin/sessions/" : "/api/sessions/") + sid;

  const $ = (id) => document.getElementById(id);
  const log = $("chat-log");
  const scroller = $("scroll");
  const banner = $("banner");
  const bannerText = $("banner-text");
  const composer = $("composer");
  const input = $("input");
  const sendButton = $("send");
  const closeButton = $("close-chat");
  const hint = $("composer-hint");
  const charCount = $("char-count");
  const closedNote = $("closed-note");
  const typing = $("typing");
  const starter = $("starter");
  const statePill = $("state-pill");
  const stateText = $("state-text");
  const panel = $("trace-panel");
  const backdrop = $("trace-backdrop");
  const traceBody = $("trace-body");
  const traceSub = $("trace-sub");
  const rawButton = $("trace-raw");
  const traceClose = $("trace-close");
  const orderPanel = $("order-panel");
  const orderHistory = $("order-history");
  const ordersToggle = $("orders-toggle");
  const ordersBackdrop = $("orders-backdrop");
  const chatHistory = $("chat-history");
  const tabOrders = $("tab-orders");
  const tabHistory = $("tab-history");
  const panelHint = $("panel-hint");
  const historyCount = $("history-count");

  const BANNERS = {
    busy: "The assistant is replying...",
    awaiting_approval: "A team member is reviewing this request. You can keep this page open; the reply will appear here.",
  };

  const UNREACHABLE = "Could not reach the server. Please try again.";
  const DRAFT_KEY = "larkspur-draft";
  const MAX_CHARS = 2000;
  const HUES = [222, 248, 268, 290, 318, 340, 8, 22, 158, 172, 190, 204];
  const CATEGORY = {
    get_order: "read", get_customer: "read", list_orders: "read", search_policy: "read",
    check_refund_eligibility: "check", check_replacement_eligibility: "check",
    issue_refund: "act", create_replacement: "act", cancel_order: "act", escalate_to_human: "act",
    send_reply: "reply",
  };
  const OUTCOME_TONE = {
    refunded: "success", replaced: "success", cancelled: "success", pending_approval: "warning",
    escalated: "violet", refused: "danger", replied_only: "sky",
  };

  let lastId = 0;
  let state = { state: "active", busy: false };
  let source = null;
  let lastRow = null; // the previous bubble's role and time, for grouping
  let messageCount = 0;
  let customerName = null;

  // ---- helpers: every piece of user or model text goes in through textContent ----
  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function icon(name) {
    const src = $("icons").content.querySelector('[data-icon="' + name + '"]');
    return src ? src.cloneNode(true) : document.createTextNode("");
  }
  document.querySelectorAll("[data-slot]").forEach((s) => s.replaceWith(icon(s.dataset.slot)));

  const json = (value) => JSON.stringify(value, null, 2);
  const money = (v) => (v === null || v === undefined ? "n/a" : "$" + Number(v).toFixed(4));
  const num = (v) => (v === null || v === undefined ? "n/a" : Number(v).toLocaleString("en-US"));
  function ms(v) {
    if (v === null || v === undefined) return "n/a";
    if (v < 1000) return Math.round(v) + " ms";
    return (v / 1000).toFixed(v < 10000 ? 2 : 1) + " s";
  }
  function initials(name) {
    const p = (name || "?").trim().split(/\s+/);
    return ((p[0] || "?")[0] + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase();
  }
  function avatar(name, size) {
    let h = 0;
    for (const ch of name || "") h = (h * 31 + ch.codePointAt(0)) >>> 0;
    const a = el("span", initials(name), "avatar" + (size ? " " + size : ""));
    a.style.setProperty("--hue", HUES[h % HUES.length]);
    a.setAttribute("aria-hidden", "true");
    return a;
  }
  function botAvatar(size) {
    const a = el("span", null, "avatar bot" + (size ? " " + size : ""));
    a.setAttribute("aria-hidden", "true");
    a.append(icon("bot"));
    return a;
  }
  const relTime = (iso) => LarkspurTime.rel(iso); // shown in IST, see time.js
  function timeEl(iso) {
    const t = el("time", relTime(iso));
    t.dataset.ts = iso || "";
    if (iso) { t.dateTime = iso; t.title = LarkspurTime.istFull(iso); }
    return t;
  }
  setInterval(() => document.querySelectorAll("time[data-ts]").forEach((t) => (t.textContent = relTime(t.dataset.ts))), 30000);
  function pill(text, tone, iconName) {
    const p = el("span", null, "pill " + (tone || "neutral"));
    if (iconName) p.append(icon(iconName));
    p.append(text);
    return p;
  }

  function scrollToEnd() { scroller.scrollTop = scroller.scrollHeight; }
  function updateStarter() { starter.hidden = readonly || messageCount > 0 || state.state === "closed"; }

  // ---- messages ----
  function addMessage(m) {
    if (m.id <= lastId) return; // already shown
    lastId = m.id;
    messageCount++;
    if (m.role === "system") {
      const row = el("div", null, "msg-system");
      row.append(el("span", m.text));
      log.append(row);
      lastRow = null;
    } else {
      const t = LarkspurTime.parse(m.created_at);
      const grouped = !!lastRow && lastRow.role === m.role && t - lastRow.t < 5 * 60 * 1000;
      const row = el("div", null, "msg-row " + m.role + (grouped ? " grouped" : ""));
      const who = m.role === "agent" ? "Assistant" : readonly ? (customerName || "Customer") : "You";
      const body = el("div", null, "msg-body");
      const meta = el("div", null, "msg-meta");
      meta.append(el("span", who, "sender"), timeEl(m.created_at));
      body.append(meta, el("div", m.text, "bubble"));
      if (m.role === "agent" && m.run_id) {
        const button = el("button", null, "trace-btn");
        button.type = "button";
        button.append(icon("activity"), "View trace");
        button.addEventListener("click", () => showTrace(m.id, button));
        body.append(button);
      }
      row.append(m.role === "agent" ? botAvatar("sm") : avatar(customerName || m.role, "sm"), body);
      log.append(row);
      lastRow = { role: m.role, t };
    }
    updateStarter();
    scrollToEnd();
  }

  function setBanner(text, isError) {
    bannerText.textContent = text;
    banner.hidden = !text;
    banner.classList.toggle("error", !!isError);
    banner.firstElementChild.replaceWith(icon(isError ? "alert" : "info"));
  }
  // Shown after applyState, which would otherwise overwrite the banner.
  function showNotice(text) { setBanner(text, true); }

  function updatePill() {
    const s = state.state;
    let label = "Active", tone = "sky", live = false;
    if (s === "closed") { label = "Closed"; tone = "neutral"; }
    else if (s === "awaiting_approval") { label = "Awaiting review"; tone = "warning"; live = true; }
    else if (state.busy) { label = "Assistant replying"; tone = "accent"; live = true; }
    else if (s === "resolved") { label = "Resolved"; tone = "success"; }
    statePill.className = "pill " + tone + (live ? " pulse" : "");
    stateText.textContent = label;
  }

  // ---- composer, banner and close button follow the session state ----
  function applyState(next) {
    const prev = state;
    state = next;
    const closed = state.state === "closed";
    const waiting = state.busy || state.state === "awaiting_approval";
    composer.hidden = readonly || closed;
    hint.hidden = readonly || closed;
    closedNote.hidden = !closed;
    input.disabled = sendButton.disabled = waiting;
    $("openers").querySelectorAll("button").forEach((b) => (b.disabled = waiting));
    if (ordersOn) {
      LarkspurOrders.setDisabled(orderHistory, waiting || closed);
      // A finished turn or a decision may have changed an order: refresh the history.
      if (prev.busy !== state.busy || prev.state !== state.state) refreshOrders();
      if (prev.state !== state.state && state.state === "closed") loadHistory();
    }
    closeButton.hidden = readonly || state.state !== "resolved";
    const text = state.state === "awaiting_approval" ? BANNERS.awaiting_approval : state.busy ? BANNERS.busy : "";
    setBanner(text, false);
    typing.hidden = !state.busy;
    updatePill();
    updateStarter();
    if (state.busy) scrollToEnd();
    if (!waiting && !closed && !readonly && !drawerOpen) input.focus();
  }

  function autosize() {
    input.style.height = "auto";
    input.style.height = Math.min(input.scrollHeight, 160) + "px";
    const n = input.value.length;
    charCount.textContent = n > MAX_CHARS - 300 ? n + " / " + MAX_CHARS : "";
  }

  async function send(event) {
    event.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    input.disabled = sendButton.disabled = true;
    let r;
    try {
      r = await fetch(sessionUrl + "/messages", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }),
      });
    } catch (e) {
      applyState(state);
      showNotice(UNREACHABLE);
      return;
    }
    if (r.ok) {
      input.value = "";
      autosize();
      applyState({ state: state.state, busy: true }); // the stream confirms it
    } else {
      const detail = (await r.json().catch(() => ({}))).detail || "Could not send the message.";
      applyState(state);
      showNotice(detail);
    }
  }

  async function closeChat() {
    closeButton.disabled = true;
    try {
      await fetch(sessionUrl + "/close", { method: "POST" });
    } catch (e) {
      showNotice(UNREACHABLE);
    }
    closeButton.disabled = false;
  }

  // ---- live updates ----
  function follow() {
    if (readonly) { // no admin event stream: poll the read-only view
      const poll = async () => {
        let closed = false;
        try { // a failed fetch or bad response just waits for the next tick
          const view = await fetch(sessionUrl).then((r) => r.json());
          view.messages.forEach(addMessage);
          applyState({ state: view.session.state, busy: !!view.session.busy });
          closed = view.session.state === "closed";
        } catch (e) { /* retry */ }
        if (!closed) setTimeout(poll, 2000);
      };
      poll();
      return;
    }
    source = new EventSource(sessionUrl + "/events?after=" + lastId);
    source.addEventListener("message", (e) => addMessage(JSON.parse(e.data)));
    source.addEventListener("state", (e) => applyState(JSON.parse(e.data)));
    // The server ends the stream of a closed session. Do not let the browser reconnect; fetch once
    // more in case the closing message landed after the last frame.
    source.onerror = async () => {
      if (state.state !== "closed" || !source) return;
      source.close();
      source = null;
      try {
        const view = await fetch(sessionUrl).then((r) => r.json());
        view.messages.forEach(addMessage);
      } catch (e) { /* the stream already delivered what it could */ }
    };
  }

  // ---- trace drawer ----
  let drawerOpen = false;
  let lastTrigger = null;
  let traceData = null;
  let rawMode = false;
  let traceToken = 0;

  function openDrawer(trigger) {
    lastTrigger = trigger || null;
    drawerOpen = true;
    panel.classList.add("open");
    backdrop.classList.add("open");
    panel.setAttribute("aria-hidden", "false");
    document.body.classList.add("drawer-open");
    traceClose.focus();
  }
  function closeDrawer() {
    if (!drawerOpen) return;
    drawerOpen = false;
    panel.classList.remove("open");
    backdrop.classList.remove("open");
    panel.setAttribute("aria-hidden", "true");
    document.body.classList.remove("drawer-open");
    if (lastTrigger) lastTrigger.focus();
  }

  const category = (name) => CATEGORY[name] || "other";
  const toolNames = (calls) => (calls || []).map((t) => t.name || (t.function && t.function.name) || "?");
  function parseArgs(args) {
    if (typeof args !== "string") return args;
    try { return JSON.parse(args); } catch (e) { return args; }
  }
  const short = (v) => (typeof v === "string" ? v : JSON.stringify(v));

  function tile(label, value, kind) {
    const t = el("div", null, "tile" + (kind ? " " + kind : ""));
    const l = el("div", null, "label");
    if (kind) l.append(el("i"));
    l.append(label);
    t.append(l, el("div", value, "value"));
    return t;
  }

  function outcomePills(e) {
    const frag = document.createDocumentFragment();
    if (e.outcome) frag.append(pill(e.outcome.replace(/_/g, " "), OUTCOME_TONE[e.outcome] || "neutral", "flag"));
    if (e.stop_reason) frag.append(pill("stop: " + e.stop_reason, "outline"));
    if (e.steps !== undefined) frag.append(pill(e.steps + (e.steps === 1 ? " step" : " steps"), "outline"));
    return frag;
  }

  function renderSummary(trace) {
    const t = trace.totals || {};
    const wrap = el("section");
    const tiles = el("div", null, "tiles");
    tiles.append(
      tile("Model calls", num(t.model_calls), "k-model"),
      tile("Tool calls", num(t.tool_calls), "k-read"),
      tile("Latency", ms(t.latency_ms)),
      tile("Tokens in", num(t.prompt_tokens)),
      tile("Tokens out", num(t.completion_tokens)),
      tile("Cost", money(t.cost_usd)),
    );
    wrap.append(tiles);
    const row = el("div", null, "outcomes");
    const multi = trace.segments.length > 1;
    trace.segments.forEach((seg, i) => {
      const end = seg.events.filter((e) => e.type === "run_end").pop();
      if (!end) return;
      if (multi) {
        if (i > 0) row.append(el("span", null, "sep"));
        row.append(el("span", i === 0 ? "Before review" : "After decision", "seg-label"));
      }
      row.append(outcomePills(end));
    });
    if (row.childNodes.length) wrap.append(row);
    return wrap;
  }

  function renderWaterfall(trace) {
    const items = [];
    trace.segments.forEach((seg, si) => {
      if (si > 0) items.push({ brk: true });
      seg.events.forEach((e) => {
        if (e.type === "model_call") items.push({ label: "model", step: e.step, ms: Number(e.latency_ms) || 0, kind: "model" });
        else if (e.type === "tool_call") items.push({ label: e.name, step: e.step, ms: Number(e.latency_ms) || 0, kind: category(e.name) });
      });
    });
    const total = items.reduce((a, i) => a + (i.ms || 0), 0);
    if (!items.some((i) => !i.brk)) return null;
    const box = el("section", null, "panel");
    const head = el("div", null, "panel-head");
    head.append(el("h3", "Latency waterfall"));
    const legend = el("div", null, "legend");
    [["Model", "model"], ["Read", "read"], ["Check", "check"], ["Act", "act"], ["Reply", "reply"]].forEach(([l, k]) => {
      const s = el("span", null, "k-" + k);
      s.append(el("i"), l);
      legend.append(s);
    });
    head.append(legend);
    box.append(head);
    const wf = el("div", null, "waterfall");
    let offset = 0;
    items.forEach((i) => {
      if (i.brk) { wf.append(el("div", "Paused for review, then resumed", "wf-break")); return; }
      const row = el("div", null, "wf-row k-" + i.kind);
      const label = el("div", null, "wf-label");
      label.append(el("span", "S" + i.step, "step"), i.label);
      label.title = "Step " + i.step + ": " + i.label;
      const track = el("div", null, "wf-track");
      const bar = el("div", null, "wf-bar");
      bar.style.left = (total ? (offset / total) * 100 : 0) + "%";
      bar.style.width = (total ? (i.ms / total) * 100 : 0) + "%";
      bar.title = i.label + ": " + ms(i.ms);
      track.append(bar);
      row.append(label, track, el("div", ms(i.ms), "wf-ms"));
      wf.append(row);
      offset += i.ms;
    });
    const axis = el("div", null, "wf-axis");
    const ticks = el("div");
    ticks.append(el("span", "0"), el("span", ms(total / 2)), el("span", ms(total)));
    axis.append(el("span"), ticks, el("span"));
    box.append(wf, axis);
    return box;
  }

  function kvList(obj) {
    const dl = el("dl", null, "kv");
    Object.keys(obj).forEach((k) => dl.append(el("dt", k), el("dd", short(obj[k]))));
    return dl;
  }

  function block(summary, content, open, asText) {
    const d = el("details", null, "block");
    d.open = !!open;
    d.append(el("summary", summary), asText ? el("p", content, "text") : el("pre", content));
    return d;
  }

  function nodeHead(kindClassIcon, title, latency, extra) {
    const head = el("div", null, "node-head");
    const kind = el("span", null, "kind");
    kind.append(icon(kindClassIcon), title);
    head.append(kind);
    (extra || []).forEach((x) => head.append(x));
    head.append(el("span", null, "spacer"));
    if (latency !== undefined) {
      const lat = el("span", null, "lat");
      lat.append(icon("clock"), ms(latency));
      head.append(lat);
    }
    return head;
  }

  function renderModelCall(e) {
    const node = el("div", null, "node k-model");
    node.append(nodeHead("cpu", "Model call", e.latency_ms));
    const stats = el("div", null, "node-stats");
    const stat = (label, value) => { const s = el("span"); s.append(el("b", value), " " + label); return s; };
    stats.append(stat("tokens in", num(e.prompt_tokens)), stat("tokens out", num(e.completion_tokens)), stat("cost", money(e.cost_usd)));
    node.append(stats);
    const names = toolNames(e.tool_calls);
    const chips = el("div", null, "node-chips");
    if (names.length) {
      chips.append(el("span", "Requested", "lbl"));
      names.forEach((n) => chips.append(el("span", n, "chip k-" + category(n))));
    } else {
      chips.append(el("span", "No tool calls requested", "lbl"));
    }
    node.append(chips);
    const content = typeof e.content === "string" ? e.content : e.content ? json(e.content) : "";
    if (content.trim()) node.append(block("Model text", content, !names.length, true));
    return node;
  }

  function renderToolCall(e) {
    const cat = category(e.name);
    const result = e.result;
    const isObj = result && typeof result === "object";
    const error = isObj && result.error;
    const paused = isObj && result.status === "paused_for_approval";
    const status = error ? pill("error", "danger status") : paused ? pill("paused", "warning status") : pill("ok", "success status");
    const node = el("div", null, "node k-" + cat);
    node.append(nodeHead("wrench", "", e.latency_ms, [el("span", e.name || "tool", "tool-name"), el("span", cat, "cat"), status]));
    const args = parseArgs(e.args);
    if (args && typeof args === "object" && Object.keys(args).length) node.append(kvList(args));
    else if (typeof args === "string" && args) node.append(el("div", args, "muted mono"));
    else node.append(el("div", "No arguments", "muted"));
    node.append(block(error ? "Result (error)" : "Result", json(result), !!error));
    return node;
  }

  function eventRow(type, detail, warn, iconName) {
    const row = el("div", null, "event-row" + (warn ? " warn" : ""));
    if (iconName) row.append(icon(iconName));
    row.append(el("span", type, "ev-type"));
    if (detail instanceof Node) row.append(detail);
    else if (detail) row.append(el("span", detail, "ev-detail"));
    return row;
  }

  function renderPaused(e) {
    const card = el("div", null, "paused-card");
    const h = el("h4");
    h.append(icon("pause"), "Paused for approval");
    card.append(h);
    (e.pending || []).forEach((p) => {
      const pl = p.payload || {};
      const item = el("div", null, "item");
      const line = el("div", null, "line");
      line.append(pill(pl.action || "action", "warning"));
      if (pl.order_id) line.append(el("span", pl.order_id, "mono"));
      if (pl.amount !== undefined) line.append(el("span", "$" + Number(pl.amount).toFixed(2), "amt"));
      if (p.approval_id !== undefined) line.append(el("span", "approval #" + p.approval_id, "muted"));
      item.append(line);
      if (pl.policy_summary) item.append(el("p", pl.policy_summary));
      if (pl.reason) item.append(el("p", "Reason: " + pl.reason));
      card.append(item);
    });
    if (e.holding_reply) {
      card.append(el("div", "Holding reply sent to the customer", "muted"));
      card.lastChild.style.marginTop = "8px";
      card.append(el("blockquote", e.holding_reply));
    }
    return card;
  }

  function genericDetail(e) {
    const rest = Object.keys(e).filter((k) => k !== "type" && k !== "ts");
    return rest.map((k) => k + "=" + short(e[k])).join("  ").slice(0, 400);
  }

  function renderEvent(e) {
    switch (e.type) {
      case "model_call": return renderModelCall(e);
      case "tool_call": return renderToolCall(e);
      case "paused": return renderPaused(e);
      case "run_start": {
        const d = el("span", null, "run-meta");
        if (e.model) d.append(el("span", e.model, "chip"));
        if (e.resumed_from) d.append(el("span", "resumed from " + e.resumed_from, "mono"));
        if (e.chat_turn) d.append(el("span", "“" + (e.chat_turn.length > 140 ? e.chat_turn.slice(0, 140) + "..." : e.chat_turn) + "”"));
        return eventRow("Run start", d, false, "play");
      }
      case "run_end": {
        const d = el("span", null, "run-meta");
        d.append(outcomePills(e));
        return eventRow("Run end", d, false, "flag");
      }
      case "model_retry":
        return eventRow("Model retry", "attempt " + e.attempt + (e.wait_s !== undefined ? ", retry in " + e.wait_s + " s" : "")
          + (e.error ? ": " + e.error : ""), true, "alert");
      case "cost_cap":
        return eventRow("Cost cap", "spent " + money(e.spent_usd) + " of the " + money(e.cap_usd) + " cap", true, "alert");
      case "superseded":
        return eventRow("Superseded", "approval #" + e.approval_id + ": " + e.action + " on " + e.order_id
          + (e.amount !== undefined ? " ($" + Number(e.amount).toFixed(2) + ")" : "") + ", " + e.decision
          + (e.reason ? " (" + e.reason + ")" : ""), true, "alert");
      case "compaction":
        return eventRow("Compaction", genericDetail(e), false, "code");
      default:
        return eventRow(String(e.type || "event").replace(/_/g, " "), genericDetail(e), false, "info");
    }
  }

  function segDivider(prev, next) {
    const d = el("div", null, "seg-divider");
    d.append(pill("Paused for review", "warning", "pause"), el("span", null, "line"));
    const a = prev.events.length ? LarkspurTime.parse(prev.events[prev.events.length - 1].ts) : NaN;
    const b = next.events.length ? LarkspurTime.parse(next.events[0].ts) : NaN;
    if (!isNaN(a) && !isNaN(b) && b >= a) {
      d.append(el("span", "waited " + ms(b - a) + " for a decision", "muted"), el("span", null, "line"));
    }
    d.append(pill("Resumed after decision", "success", "play"));
    return d;
  }

  function renderTimeline(trace) {
    const box = el("section", null, "panel");
    const head = el("div", null, "panel-head");
    head.append(el("h3", "Timeline"));
    box.append(head);
    const tl = el("div", null, "timeline");
    trace.segments.forEach((seg, si) => {
      if (si > 0) tl.append(segDivider(trace.segments[si - 1], seg));
      let group = null;
      let current;
      seg.events.forEach((e) => {
        const stepped = e.step !== undefined && e.step !== null && e.type !== "run_start" && e.type !== "run_end";
        if (!stepped) { group = null; current = undefined; tl.append(renderEvent(e)); return; }
        if (!group || current !== e.step) {
          current = e.step;
          group = el("div", null, "step-group");
          const sh = el("div", null, "step-head");
          if (e.step === 0 && si > 0) sh.append("Decision applied");
          else sh.append("Step", el("span", String(e.step), "num"));
          group.append(sh, el("div", null, "nodes"));
          tl.append(group);
        }
        group.lastChild.append(renderEvent(e));
      });
    });
    box.append(tl);
    return box;
  }

  function renderTrace() {
    const trace = traceData;
    if (rawMode) { traceBody.replaceChildren(el("pre", json(trace), "code raw")); return; }
    const parts = [renderSummary(trace), renderWaterfall(trace), renderTimeline(trace)].filter(Boolean);
    traceBody.replaceChildren(...parts);
  }

  function traceMessage(text, iconName) {
    const box = el("div", null, "empty");
    const i = el("div", null, "empty-icon");
    i.append(icon(iconName || "activity"));
    box.append(i, el("p", text));
    return box;
  }

  async function showTrace(mid, trigger) {
    const token = ++traceToken;
    openDrawer(trigger);
    traceData = null;
    rawButton.disabled = true;
    traceSub.textContent = "Message #" + mid;
    const loading = el("div", null, "loading");
    loading.append(el("span", null, "spinner"), "Loading trace...");
    traceBody.replaceChildren(loading);
    let r;
    try {
      r = await fetch(sessionUrl + "/messages/" + mid + "/trace");
    } catch (e) {
      if (token === traceToken) traceBody.replaceChildren(traceMessage(UNREACHABLE, "alert"));
      return;
    }
    if (token !== traceToken) return;
    if (!r.ok) { traceBody.replaceChildren(traceMessage("No trace for this message.")); return; }
    const data = await r.json();
    if (token !== traceToken) return;
    traceData = data;
    rawButton.disabled = false;
    traceSub.textContent = data.segments.map((s) => s.run_id).join("  +  ");
    renderTrace();
    traceBody.scrollTop = 0;
  }

  rawButton.addEventListener("click", () => {
    if (!traceData) return;
    rawMode = !rawMode;
    rawButton.setAttribute("aria-pressed", String(rawMode));
    renderTrace();
  });
  traceClose.addEventListener("click", closeDrawer);
  backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && drawerOpen) closeDrawer(); });

  // ---- order history panel ----
  let ordersOn = false;
  let ordersTimer = null;
  function refreshOrders() {
    clearTimeout(ordersTimer);
    ordersTimer = setTimeout(async () => {
      await LarkspurOrders.load(orderHistory, { onAsk: askAbout });
      LarkspurOrders.setDisabled(orderHistory, state.busy || (state.state !== "active" && state.state !== "resolved"));
    }, 300);
  }
  function setOrdersOpen(open) { // the slide-over on narrow screens; the wide layout ignores it
    orderPanel.classList.toggle("open", open);
    ordersBackdrop.classList.toggle("open", open);
    ordersToggle.setAttribute("aria-expanded", String(open));
  }
  function askAbout(text) {
    if (input.disabled || composer.hidden) return;
    input.value = text;
    autosize();
    setOrdersOpen(false);
    input.focus();
    input.setSelectionRange(text.length, text.length);
  }
  // ---- earlier chats tab ----
  let historyItems = [];
  function showTab(name) {
    const orders = name === "orders";
    tabOrders.setAttribute("aria-selected", String(orders));
    tabHistory.setAttribute("aria-selected", String(!orders));
    tabOrders.tabIndex = orders ? 0 : -1;
    tabHistory.tabIndex = orders ? -1 : 0;
    orderHistory.hidden = !orders;
    chatHistory.hidden = orders;
    panelHint.textContent = orders ? "Pick a question to put it in the chat box."
                                   : "Your closed chats, newest first. Read only.";
  }
  function historyList() {
    if (!historyItems.length) {
      const empty = el("div", null, "order-empty");
      empty.append(icon("message"), el("p", "No earlier chats yet. Closed chats appear here."));
      chatHistory.replaceChildren(empty);
      return;
    }
    const list = el("div", null, "order-list");
    historyItems.forEach((h) => {
      const card = el("button", null, "history-card");
      card.type = "button";
      const top = el("div", null, "history-top");
      top.append(el("span", LarkspurTime.ist(h.created_at), "history-when"),
                 el("span", h.message_count === 1 ? "1 message" : h.message_count + " messages", "pill neutral"));
      card.title = "Started " + LarkspurTime.istFull(h.created_at);
      card.append(top, el("p", h.preview || "(no message)", "history-preview"));
      card.addEventListener("click", () => openEarlier(h));
      list.append(card);
    });
    chatHistory.replaceChildren(list);
  }
  async function openEarlier(h) {
    const view = el("div", null, "history-view");
    const back = el("button", null, "sm history-back");
    back.type = "button";
    back.append(document.createTextNode("All earlier chats"));
    back.addEventListener("click", historyList);
    const head = el("div", null, "history-view-head");
    head.append(back, el("span", LarkspurTime.ist(h.created_at) + (h.closed_at ? " to " + LarkspurTime.ist(h.closed_at) : ""), "history-when"));
    const hlog = el("div", null, "history-log");
    hlog.append(el("div", null, "order-card skeleton"));
    view.append(head, hlog);
    chatHistory.replaceChildren(view);
    try {
      const r = await fetch("/api/sessions/" + encodeURIComponent(h.id));
      if (!r.ok) throw new Error("status " + r.status);
      const data = await r.json();
      hlog.replaceChildren(...data.messages.map((m) => {
        if (m.role === "system") return el("div", m.text, "h-msg system");
        const row = el("div", null, "h-msg " + m.role);
        const meta = el("div", null, "h-meta");
        meta.append(el("span", m.role === "agent" ? "Assistant" : "You"), el("span", LarkspurTime.ist(m.created_at)));
        row.append(meta, el("div", m.text, "h-bubble"));
        return row;
      }));
    } catch (e) {
      hlog.replaceChildren(el("p", "Could not load this chat.", "error-text"));
    }
  }
  async function loadHistory() {
    try {
      const r = await fetch("/api/history", { cache: "no-store" });
      if (!r.ok) throw new Error("status " + r.status);
      // The open chat is not in the list (only closed chats are), unless it has just closed.
      historyItems = (await r.json()).filter((h) => h.id !== sid || state.state === "closed");
    } catch (e) {
      historyItems = [];
    }
    historyCount.hidden = !historyItems.length;
    historyCount.textContent = historyItems.length;
    if (!chatHistory.querySelector(".history-view")) historyList();
    $("welcome-back").hidden = !historyItems.length || messageCount > 0;
  }

  function startOrders() {
    ordersOn = true;
    orderPanel.hidden = false;
    ordersToggle.hidden = false;
    document.querySelector(".chat-shell").classList.add("with-orders");
    ordersToggle.addEventListener("click", () => setOrdersOpen(!orderPanel.classList.contains("open")));
    $("orders-close").addEventListener("click", () => setOrdersOpen(false));
    ordersBackdrop.addEventListener("click", () => setOrdersOpen(false));
    tabOrders.addEventListener("click", () => showTab("orders"));
    tabHistory.addEventListener("click", () => showTab("history"));
    $("open-history").addEventListener("click", () => { showTab("history"); setOrdersOpen(true); });
    [tabOrders, tabHistory].forEach((t) => t.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
      const next = t === tabOrders ? tabHistory : tabOrders;
      showTab(next === tabOrders ? "orders" : "history");
      next.focus();
    }));
    loadHistory();
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && orderPanel.classList.contains("open")) setOrdersOpen(false);
    });
    refreshOrders();
  }

  // ---- header ----
  async function fillHeader(session) {
    let name = null;
    try {
      const customers = await fetch("/api/customers").then((r) => r.json());
      const found = customers.find((c) => c.id === session.customer_id);
      if (found) name = found.name;
    } catch (e) { /* fall back to the email */ }
    customerName = name || (session.customer_email || "Customer").split("@")[0];
    $("conv-name").textContent = customerName;
    $("conv-email").textContent = session.customer_email || "";
    $("conv-avatar").replaceWith(avatar(customerName));
  }

  // ---- start ----
  async function start() {
    const r = await fetch(sessionUrl);
    if (!r.ok) { location.href = "/"; return; } // not signed in as this session's customer
    const view = await r.json();
    $("title").textContent = readonly ? "Session for " + view.session.customer_email : "Support chat";
    if (readonly) {
      const home = $("home");
      home.href = "/admin/approvals";
      home.textContent = "Back to queue";
      $("admin-link").hidden = true;
      $("readonly-pill").hidden = false;
      $("closed-text").textContent = "This conversation is closed.";
    } else {
      $("closed-text").textContent = "This chat is closed. Sign in again to start a new one.";
    }
    await fillHeader(view.session);
    if (!readonly) startOrders();
    view.messages.forEach(addMessage);
    applyState({ state: view.session.state, busy: !!view.session.busy });
    if (!readonly && !messageCount && view.session.state !== "closed") {
      let draft = null;
      try { draft = sessionStorage.getItem(DRAFT_KEY); sessionStorage.removeItem(DRAFT_KEY); } catch (e) { /* storage off */ }
      if (draft && !input.value) { input.value = draft; autosize(); }
    }
    if (!readonly && view.session.state === "closed") return;
    follow();
  }

  composer.addEventListener("submit", send);
  input.addEventListener("input", autosize);
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
      e.preventDefault();
      if (sendButton.disabled) return;
      if (composer.requestSubmit) composer.requestSubmit(); else sendButton.click();
    }
  });
  $("openers").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b || input.disabled) return;
    input.value = b.textContent;
    autosize();
    input.focus();
  });
  closeButton.addEventListener("click", closeChat);
  start();
})();
