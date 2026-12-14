// Team queue: pending approvals (oldest first) with Approve/Deny, escalations to a person with
// Mark handled, and a recent list of both.
(function () {
  const queue = document.getElementById("approval-queue");
  const recent = document.getElementById("recent-decisions");
  const live = document.getElementById("live");
  const liveText = document.getElementById("live-text");
  const countPending = document.getElementById("count-pending");
  const countDecided = document.getElementById("count-decided");
  const escQueue = document.getElementById("escalation-queue");
  const countEscalated = document.getElementById("count-escalated");
  const escDrafts = {}; // reply text per escalation id
  const handled = new Set(); // escalations this page already marked handled
  const escSeen = new Set();
  const ORDER_STATUS = { placed: "sky", shipped: "violet", delivered: "success", cancelled: "neutral" };
  const drafts = {}; // note text per approval id, kept across refreshes
  const decided = new Set(); // approvals this page already acted on
  const seen = new Set(); // cards already shown once: only new ones animate in
  const HUES = [222, 248, 268, 290, 318, 340, 8, 22, 158, 172, 190, 204];
  const ACTIONS = {
    refund: ["Refund", "accent"], replacement: ["Replacement", "violet"], replace: ["Replacement", "violet"],
    cancel: ["Cancellation", "danger"], cancellation: ["Cancellation", "danger"], cancel_order: ["Cancellation", "danger"],
  };
  const ROLES = { customer: "Customer", agent: "Assistant", system: "System" };

  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function icon(name) {
    const src = document.getElementById("icons").content.querySelector('[data-icon="' + name + '"]');
    return src ? src.cloneNode(true) : document.createTextNode("");
  }
  document.querySelectorAll("[data-slot]").forEach((s) => s.replaceWith(icon(s.dataset.slot)));
  const usd = (v) => "$" + Number(v).toFixed(2);
  function initials(name) {
    const p = (name || "?").trim().split(/\s+/);
    return ((p[0] || "?")[0] + (p.length > 1 ? p[p.length - 1][0] : "")).toUpperCase();
  }
  function avatar(name) {
    let h = 0;
    for (const ch of name || "") h = (h * 31 + ch.codePointAt(0)) >>> 0;
    const a = el("span", initials(name), "avatar");
    a.style.setProperty("--hue", HUES[h % HUES.length]);
    a.setAttribute("aria-hidden", "true");
    return a;
  }
  const relTime = (iso) => LarkspurTime.rel(iso); // shown in IST, see time.js
  function actionPill(action) {
    const [label, tone] = ACTIONS[action] || [String(action || "Action").replace(/_/g, " "), "neutral"];
    return el("span", label, "pill " + tone);
  }
  const actionLabel = (action) => (ACTIONS[action] || [String(action || "Action")])[0];
  const titled = (text, child) => { const d = el("div"); d.append(el("div", text, "sub-title"), child); return d; };

  function itemsTable(items) {
    const wrap = el("div", null, "table-wrap");
    const table = el("table", null, "items");
    const head = el("tr");
    [["Item"], ["ID"], ["Price", "num"], ["Qty", "num"]].forEach(([t, c]) => head.append(el("th", t, c)));
    const thead = el("thead");
    thead.append(head);
    const tbody = el("tbody");
    items.forEach((i) => {
      const row = el("tr");
      row.append(el("td", i.name), el("td", i.id, "id"), el("td", usd(i.price), "num"), el("td", "x " + i.qty, "num"));
      tbody.append(row);
    });
    if (!items.length) {
      const row = el("tr");
      const td = el("td", "No items found", "muted");
      td.colSpan = 4;
      row.append(td);
      tbody.append(row);
    }
    table.append(thead, tbody);
    wrap.append(table);
    return wrap;
  }

  function remediesList(prior) {
    const box = el("div", null, "remedies");
    const add = (label, tone, amount, ids, when) => {
      const row = el("div", null, "row");
      row.append(el("span", label, "pill " + tone), el("strong", usd(amount)), el("span", "items " + ids, "muted mono"));
      if (when) row.append(el("span", relTime(when), "muted"));
      box.append(row);
    };
    prior.refunds.forEach((r) => add("Refund", "accent", r.amount, r.item_ids, r.created_at));
    prior.replacements.forEach((r) => add("Replacement", "violet", r.value, r.item_ids, r.created_at));
    if (!box.childNodes.length) box.append(el("span", "None on this order yet", "muted"));
    return box;
  }

  function transcript(messages) {
    const box = el("div", null, "transcript");
    messages.forEach((m) => {
      const line = el("div", null, "t-line " + m.role);
      line.append(el("span", ROLES[m.role] || m.role, "role"), el("span", m.text, "txt"));
      box.append(line);
    });
    if (!messages.length) box.append(el("span", "No messages yet", "muted"));
    return box;
  }

  async function decide(approval, decision, note, buttons, status) {
    buttons.forEach((b) => (b.disabled = true));
    decided.add(approval.id);
    status.className = "status-msg";
    status.textContent = "Sending...";
    let r;
    try {
      r = await fetch("/api/admin/approvals/" + approval.id, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision, note: note || null }),
      });
    } catch (e) {
      decided.delete(approval.id);
      buttons.forEach((b) => (b.disabled = false));
      status.className = "status-msg bad";
      status.textContent = "Could not reach the server. Please try again.";
      return;
    }
    status.className = "status-msg " + (r.ok ? "ok" : "bad");
    status.textContent = r.status === 409 ? "Already decided" : r.ok ? "Sent" : "Error " + r.status;
  }

  function renderCard(a) {
    const p = a.payload;
    const card = el("article", null, "card approval" + (seen.has(a.id) ? "" : " new"));
    seen.add(a.id);
    card.dataset.id = a.id;

    const top = el("div", null, "approval-top");
    const age = el("span", null, "age");
    age.append(icon("clock"), relTime(a.created_at));
    age.title = "Requested " + LarkspurTime.istFull(a.created_at);
    top.append(actionPill(p.action), el("span", "Order " + p.order_id, "order"), age);

    const main = el("div", null, "approval-main");
    const money = el("div");
    money.append(el("div", usd(p.amount), "amount"));
    let sub = actionLabel(p.action).toLowerCase() + " requested";
    if (p.cumulative_total !== undefined && p.cumulative_total !== null && Number(p.cumulative_total) !== Number(p.amount)) {
      sub += ", " + usd(p.cumulative_total) + " in total on this order";
    }
    money.append(el("div", sub, "amount-sub"));
    const person = el("div", null, "person");
    const who = el("div");
    who.append(el("div", a.customer_name || "Unknown customer", "name"), el("div", a.customer_email || "no email", "email"));
    person.append(avatar(a.customer_name || a.customer_email || "?"), who);
    main.append(money, person);

    const policy = el("div", null, "policy-callout");
    const policyText = el("div");
    policyText.append(el("strong", "Policy check"), p.policy_summary || "No policy summary");
    policy.append(icon("shield"), policyText);

    const reason = el("blockquote", null, "reason");
    reason.append(el("span", "Agent's reason", "who"), p.reason || "No reason given");

    const grid = el("div", null, "approval-grid");
    const left = el("div");
    left.append(titled("Items on the order", itemsTable(a.items)));
    const priorBlock = titled("Prior refunds and replacements", remediesList(a.prior_remedies));
    priorBlock.style.marginTop = "16px";
    left.append(priorBlock);
    const right = el("div");
    right.append(titled("Latest messages", transcript(a.recent_messages)));
    const link = el("a", null, "open-link");
    link.href = "/admin/sessions/" + a.session_id;
    link.append("Open conversation", icon("external"));
    right.append(link);
    grid.append(left, right);

    const decideBox = el("div", null, "decide");
    const note = el("textarea");
    note.placeholder = "Note for the record (optional, shared with the customer)";
    note.setAttribute("aria-label", "Note for approval " + a.id);
    note.value = drafts[a.id] || "";
    note.addEventListener("input", () => (drafts[a.id] = note.value));
    const status = el("span", decided.has(a.id) ? "Sent" : "", "status-msg" + (decided.has(a.id) ? " ok" : ""));
    status.setAttribute("role", "status");
    const approve = el("button", null, "approve");
    approve.append(icon("check"), "Approve");
    const deny = el("button", null, "deny");
    deny.append(icon("x"), "Deny");
    const buttons = [approve, deny];
    if (decided.has(a.id)) buttons.forEach((b) => (b.disabled = true));
    approve.addEventListener("click", () => decide(a, "approve", note.value, buttons, status));
    deny.addEventListener("click", () => decide(a, "deny", note.value, buttons, status));
    const actions = el("div", null, "actions");
    actions.append(approve, deny, status);
    decideBox.append(note, actions);

    card.append(top, main, policy, reason, grid, decideBox);
    return card;
  }

  function emptyQueue() {
    const box = el("div", null, "card empty");
    const i = el("div", null, "empty-icon");
    i.append(icon("inbox"));
    box.append(i, el("h3", "All caught up"), el("p", "No requests waiting for approval. New ones appear here automatically."));
    return box;
  }

  function renderRecent(a) {
    const p = a.payload;
    const row = el("div", null, "recent-row");
    const approved = a.status === "approved";
    row.append(el("span", approved ? "Approved" : a.status === "denied" ? "Denied" : a.status,
      "pill " + (approved ? "success" : "danger") + " status-" + a.status));
    const what = el("div", null, "what");
    const line = el("div");
    line.append(el("b", actionLabel(p.action)), " on ", el("span", p.order_id, "mono"), ", " + usd(p.amount));
    what.append(line);
    if (a.note) what.append(el("div", "Note: " + a.note, "note"));
    const when = el("div", null, "when");
    when.append(el("span", relTime(a.decided_at)));
    when.title = "Decided " + LarkspurTime.istFull(a.decided_at);
    const link = el("a", "Conversation");
    link.href = "/admin/sessions/" + a.session_id;
    when.append(link);
    row.append(what, when);
    return row;
  }

  // ---- escalations ----
  async function markHandled(e, note, button, status) {
    button.disabled = true;
    handled.add(e.id);
    status.className = "status-msg";
    status.textContent = "Saving...";
    let r;
    try {
      r = await fetch("/api/admin/escalations/" + e.id, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ note: note || null }),
      });
    } catch (err) {
      handled.delete(e.id);
      button.disabled = false;
      status.className = "status-msg bad";
      status.textContent = "Could not reach the server. Please try again.";
      return;
    }
    if (!r.ok && r.status !== 409) { handled.delete(e.id); button.disabled = false; }
    status.className = "status-msg " + (r.ok ? "ok" : "bad");
    status.textContent = r.status === 409 ? "Already handled" : r.ok ? "Marked handled" : "Error " + r.status;
  }

  function orderSummary(o) {
    const box = el("div", null, "esc-order");
    const head = el("div", null, "esc-order-head");
    head.append(el("span", o.id, "mono"), el("span", o.status, "pill " + (ORDER_STATUS[o.status] || "neutral")),
                el("strong", usd(o.total)));
    box.append(head, itemsTable(o.items));
    return box;
  }

  function renderEscalation(e) {
    const card = el("article", null, "card approval escalation" + (escSeen.has(e.id) ? "" : " new"));
    escSeen.add(e.id);
    card.dataset.id = e.id;

    const top = el("div", null, "approval-top");
    const age = el("span", null, "age");
    age.append(icon("clock"), relTime(e.created_at));
    age.title = "Escalated " + LarkspurTime.istFull(e.created_at);
    const flag = el("span", null, "pill violet");
    flag.append(icon("flag"), "Escalated");
    top.append(flag, el("span", e.order_id ? "Order " + e.order_id : "No order given", "order"), age);

    const main = el("div", null, "approval-main");
    const person = el("div", null, "person");
    const who = el("div");
    who.append(el("div", e.customer_name || "Unknown customer", "name"),
               el("div", e.customer_email || "no email on record", "email"));
    person.append(avatar(e.customer_name || e.customer_email || "?"), who);
    const chat = el("span", e.session_state ? "Chat " + e.session_state.replace(/_/g, " ") : "No chat linked",
                    "pill " + (e.session_state === "closed" || !e.session_state ? "neutral" : "sky"));
    main.append(person, chat);

    const reason = el("blockquote", null, "reason");
    reason.append(el("span", "Why the assistant escalated", "who"), e.reason || "No reason given");

    const grid = el("div", null, "approval-grid");
    const left = el("div");
    left.append(titled("Order", e.order ? orderSummary(e.order) : el("span", "The assistant did not name an order.", "muted")));
    const right = el("div");
    right.append(titled("Latest messages", transcript(e.recent_messages || [])));
    if (e.session_id) {
      const link = el("a", null, "open-link");
      link.href = "/admin/sessions/" + e.session_id;
      link.append("Open conversation", icon("external"));
      right.append(link);
    }
    grid.append(left, right);

    const box = el("div", null, "decide");
    const canPost = e.session_id && e.session_state && e.session_state !== "closed";
    const note = el("textarea");
    note.placeholder = canPost ? "Reply to the customer (optional, posted in their chat)"
                               : "Note for the record (optional; the chat is closed, so it is not posted)";
    note.setAttribute("aria-label", "Note for escalation " + e.id);
    note.maxLength = 2000;
    note.value = escDrafts[e.id] || "";
    note.addEventListener("input", () => (escDrafts[e.id] = note.value));
    const status = el("span", handled.has(e.id) ? "Marked handled" : "", "status-msg" + (handled.has(e.id) ? " ok" : ""));
    status.setAttribute("role", "status");
    const done = el("button", null, "approve");
    done.append(icon("check"), "Mark handled");
    done.disabled = handled.has(e.id);
    done.addEventListener("click", () => markHandled(e, note.value, done, status));
    const actions = el("div", null, "actions");
    actions.append(done, status);
    box.append(note, actions);

    card.append(top, main, reason, grid, box);
    return card;
  }

  function emptyEscalations() {
    const box = el("div", null, "card empty compact");
    const i = el("div", null, "empty-icon");
    i.append(icon("flag"));
    box.append(i, el("h3", "No escalations"), el("p", "When the assistant hands a conversation to a person, it appears here."));
    return box;
  }

  function renderHandled(e) {
    const row = el("div", null, "recent-row");
    row.append(el("span", "Handled", "pill violet"));
    const what = el("div", null, "what");
    const line = el("div");
    line.append(el("b", "Escalation"), e.order_id ? " on " : "", e.order_id ? el("span", e.order_id, "mono") : "",
                e.customer_name ? ", " + e.customer_name : "");
    what.append(line, el("div", "Reason: " + (e.reason || "none given"), "note"));
    if (e.note) what.append(el("div", "Note: " + e.note, "note"));
    const when = el("div", null, "when");
    when.append(el("span", relTime(e.handled_at)));
    when.title = "Handled " + LarkspurTime.istFull(e.handled_at);
    if (e.session_id) {
      const link = el("a", "Conversation");
      link.href = "/admin/sessions/" + e.session_id;
      when.append(link);
    }
    row.append(what, when);
    return row;
  }

  function setLive(ok) {
    live.classList.toggle("offline", !ok);
    liveText.textContent = ok ? "Live, updates every 2 s" : "Reconnecting...";
  }

  async function refresh() {
    try {
      const [data, esc] = await Promise.all([
        fetch("/api/admin/approvals").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
        fetch("/api/admin/escalations").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
      ]);
      const active = document.activeElement;
      // Skip re-rendering the queues while a note is being typed, so the textarea keeps focus.
      if (!(active && active.tagName === "TEXTAREA")) {
        queue.replaceChildren(...(data.pending.length ? data.pending.map(renderCard) : [emptyQueue()]));
        escQueue.replaceChildren(...(esc.open.length ? esc.open.map(renderEscalation) : [emptyEscalations()]));
      }
      const at = (iso) => LarkspurTime.parse(iso) || 0;
      const done = data.recent.map((a) => ({ at: at(a.decided_at), node: () => renderRecent(a) }))
        .concat(esc.handled.map((e) => ({ at: at(e.handled_at), node: () => renderHandled(e) })))
        .sort((x, y) => y.at - x.at)
        .slice(0, 20);
      recent.replaceChildren(...(done.length ? done.map((d) => d.node()) : [el("p", "Nothing done yet.", "muted empty")]));
      countPending.textContent = data.pending.length;
      countEscalated.textContent = esc.open.length;
      countDecided.textContent = data.recent.length + esc.handled.length;
      setLive(true);
    } catch (e) { setLive(false); /* keep the last view; the next tick retries */ }
  }

  refresh();
  setInterval(refresh, 2000);
})();
