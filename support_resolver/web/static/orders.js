// Order history for the signed-in customer: one card per order, newest first, with question chips.
// Used by the sign-in page (after a customer is picked) and the chat page's side panel.
// Every value goes in through textContent. Usage:
//   LarkspurOrders.load(container, { onAsk(text) {...}, compact: false })  -> Promise<data|null>
(function () {
  const STATUS = {
    placed: { label: "Placed", tone: "sky" },
    shipped: { label: "Shipped", tone: "violet" },
    delivered: { label: "Delivered", tone: "success" },
    cancelled: { label: "Cancelled", tone: "neutral" },
  };
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined && text !== null) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function icon(name) {
    const tpl = document.getElementById("icons");
    const src = tpl && tpl.content.querySelector('[data-icon="' + name + '"]');
    return src ? src.cloneNode(true) : document.createTextNode("");
  }
  const money = (v) => "$" + Number(v || 0).toFixed(2);

  function parseDay(iso) { // "2026-11-20" as a local date, so the day never shifts with the time zone
    const [y, m, d] = String(iso).split("-").map(Number);
    return new Date(y, m - 1, d);
  }
  function shortDate(iso) {
    const d = parseDay(iso);
    return MONTHS[d.getMonth()] + " " + d.getDate();
  }
  function ago(iso, today) { // relative to the store's fixed TODAY, not the browser clock
    const days = Math.round((parseDay(today) - parseDay(iso)) / 86400000);
    if (days <= 0) return "today";
    if (days === 1) return "yesterday";
    return days + " days ago";
  }

  // What the customer is most likely to ask about an order in this state.
  function questions(o) {
    const id = o.id;
    if (o.status === "placed") return [
      ["Cancel it", "I'd like to cancel order " + id + "."],
      ["When will it ship?", "When will order " + id + " ship?"],
    ];
    if (o.status === "shipped") return [
      ["Where is it?", "Where is my order " + id + "? It hasn't arrived yet."],
      ["Cancel it", "Can I still cancel order " + id + "?"],
    ];
    if (o.status === "delivered") return [
      ["Arrived damaged", "My order " + id + " arrived damaged. Can I get a refund?"],
      ["Replace an item", "An item in order " + id + " is faulty. Can I get a replacement?"],
      ["Return it", "I'd like to return order " + id + " for a refund."],
    ];
    return [["Refund status", "Order " + id + " was cancelled. Has my refund gone through?"]];
  }

  function milestone(o, today) {
    if (o.status === "delivered" && o.delivered_date) return "Delivered " + ago(o.delivered_date, today);
    if (o.status === "shipped" && o.shipped_date) return "Shipped " + ago(o.shipped_date, today);
    if (o.status === "cancelled") return "Cancelled";
    return "Not shipped yet";
  }

  function orderCard(o, today, opts) {
    const card = el("article", null, "order-card");
    card.dataset.orderId = o.id;
    const st = STATUS[o.status] || { label: o.status, tone: "neutral" };

    const head = el("div", null, "order-head");
    const idWrap = el("div", null, "order-id");
    idWrap.append(el("span", o.id, "mono"), el("span", st.label, "pill " + st.tone));
    head.append(idWrap, el("span", money(o.total), "order-total"));

    const meta = el("div", null, "order-meta");
    const clock = icon("clock");
    meta.append(clock, el("span", "Ordered " + shortDate(o.placed_date) + " · " + milestone(o, today)));

    const flags = el("div", null, "order-flags");
    if (o.under_review) {
      const f = el("span", null, "pill warning");
      f.append(icon("pause"), document.createTextNode("Under review"));
      flags.append(f);
    }
    if (o.escalation) {
      const f = el("span", null, "pill " + (o.escalation === "open" ? "violet" : "neutral"));
      f.append(icon("flag"), document.createTextNode(o.escalation === "open" ? "With our team" : "Team followed up"));
      f.title = o.escalation === "open" ? "Escalated to a person, who will get back to you" : "A team member handled the escalation";
      flags.append(f);
    }
    if (o.refunded > 0) {
      const f = el("span", null, "pill success");
      f.append(icon("check"), document.createTextNode("Refunded " + money(o.refunded)));
      flags.append(f);
    }
    if (o.replaced > 0) {
      const f = el("span", null, "pill violet");
      f.append(icon("check"), document.createTextNode(o.replaced === 1 ? "Replacement sent" : o.replaced + " replacements"));
      flags.append(f);
    }

    const items = el("details", null, "order-items");
    const n = o.items.reduce((s, i) => s + i.qty, 0);
    const preview = o.items.map((i) => i.name).join(", ");
    const summary = el("summary");
    summary.append(el("span", n === 1 ? "1 item" : n + " items", "count"), el("span", preview, "preview"));
    items.append(summary);
    const ul = el("ul");
    o.items.forEach((i) => {
      const li = el("li");
      li.append(el("span", i.name, "name"), el("span", "x" + i.qty, "qty"), el("span", money(i.price), "price"));
      ul.append(li);
    });
    items.append(ul);
    if (opts.expanded) items.open = true;

    const chips = el("div", null, "order-chips");
    questions(o).forEach(([label, text]) => {
      const b = el("button", label, "ask-chip");
      b.type = "button";
      b.dataset.text = text;
      b.title = text;
      chips.append(b);
    });
    const ask = el("button", null, "ask-chip open-ask");
    ask.type = "button";
    ask.dataset.text = "About order " + o.id + ": ";
    ask.title = "Start a question about " + o.id;
    ask.append(icon("message"), document.createTextNode("Ask about it"));
    chips.append(ask);

    card.append(head, meta);
    if (flags.childElementCount) card.append(flags);
    card.append(items, chips);
    return card;
  }

  function render(container, data, opts) {
    const list = el("div", null, "order-list");
    if (!data.orders.length) {
      const empty = el("div", null, "order-empty");
      empty.append(icon("inbox"), el("p", "No orders yet."));
      list.append(empty);
    } else {
      data.orders.forEach((o, i) => list.append(orderCard(o, data.today, { expanded: opts.expandFirst && i === 0 })));
    }
    list.addEventListener("click", (e) => {
      const b = e.target.closest("button.ask-chip");
      if (!b || b.disabled || !opts.onAsk) return;
      opts.onAsk(b.dataset.text, b);
    });
    container.replaceChildren(list);
    return list;
  }

  function setDisabled(container, disabled) {
    container.querySelectorAll("button.ask-chip").forEach((b) => (b.disabled = disabled));
  }

  async function load(container, opts) {
    opts = opts || {};
    if (!container.childElementCount) {
      container.replaceChildren(...[0, 1, 2].map(() => el("div", null, "order-card skeleton")));
    }
    try {
      const r = await fetch("/api/orders", { cache: "no-store" });
      if (!r.ok) throw new Error("status " + r.status);
      const data = await r.json();
      // Keep any open item lists open across refreshes.
      const open = new Set([...container.querySelectorAll(".order-card")]
        .filter((c) => c.querySelector("details[open]")).map((c) => c.dataset.orderId));
      render(container, data, opts);
      open.forEach((id) => {
        const d = container.querySelector('.order-card[data-order-id="' + id + '"] details');
        if (d) d.open = true;
      });
      return data;
    } catch (e) {
      const p = el("p", "Could not load orders.", "error-text");
      container.replaceChildren(p);
      return null;
    }
  }

  window.LarkspurOrders = { load, setDisabled };
})();
