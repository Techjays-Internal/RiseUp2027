"""
Web UI for the Shop Operations Agent.

    streamlit run app.py

The app is a thin layer over run_agent(). It has five pages, listed in the
sidebar:

    Ask the agent   the question box, the live steps, the answer and drafts
    Orders          proposals waiting for a decision, orders on the way
                    (mark delivered / cancel) and the order history
    Needs attention low-stock items and batches that will not sell in time
    Shop data       the full stock table and the batches close to expiry
    Settings        step limit, approval on/off and "Reset demo data"

With approval on (the default), the agent pauses before it saves a purchase
order or a promo. The page shows each proposal with Approve / Reject, and
resume_agent() continues the run with the manager's decisions.

Streamlit re-runs this whole script from top to bottom on every click, so
anything that must survive a click lives in st.session_state.
"""

import json
import queue
import threading

import streamlit as st

from data.seed import seed
from shop_agent.agent import (DEFAULT_MAX_STEPS, describe_draft, list_waiting, resume_agent,
                              run_agent)
from shop_agent.tools import (DB_PATH, ROOT, close_order, get_expiring_batches, get_stock,
                              list_orders)

EXAMPLES = [
    "What should I order this week?",
    "What is about to go to waste, and what should I do?",
    "What's low on stock right now?",
    "Sugar sales look much higher lately. Should I order a lot more than usual?",
]

st.set_page_config(page_title="Shop Operations Agent", layout="wide")

if not DB_PATH.exists():  # first start on a fresh clone
    seed()


def describe(event: dict) -> str | None:
    """One readable line for a trace event, shown live while the agent works."""
    if event["type"] == "model_call":
        if event.get("error"):
            return f":red[Model call failed: {event['error']}]"
        if event["requested"] == "final":
            return f"**Step {event['step']}** · writing the answer"
        names = ", ".join(call["tool"] for call in event["requested"])
        return f"**Step {event['step']}** · the model asked for: `{names}`"
    if event["type"] == "tool_call":
        args = ", ".join(f"{k}={v!r}" for k, v in event["args"].items() if k != "reason")
        status = " :red[(returned an error)]" if event.get("error") else ""
        return f"**Step {event['step']}** · ran `{event['tool']}({args})`{status}"
    if event["type"] == "approval_request":
        return f"**Paused** · `{event['tool']}` needs your decision"
    if event["type"] == "approval":
        return f"**You chose** · {event['decision']} · {event['item']}"
    if event["type"] == "guard":
        where = f" on `{event['tool']}`" if event.get("tool") else ""
        return f":orange[**Safety check**] · {GUARD_LABELS.get(event['guard'], event['guard'])}{where}"
    return None


# What each harness guard means, in the manager's words.
GUARD_LABELS = {
    "budget": "cost limit reached, run stopped",
    "loop": "the agent repeated a step it had already done",
    "schema": "a request with invalid inputs was refused",
    "context_trim": "older results were shortened to keep the conversation small",
    "untrusted_output": "a result contained text that looked like an instruction; it was flagged",
    "gateway_retry": "the model could not reach its tools; it was asked once more",
}


def run_with_live_steps(start, question: str, earlier_trace: list) -> dict:
    """Run the agent on a background thread and show its steps as they arrive.

    `start` is a function that takes on_event and returns the agent's result:
    either a new question (run_agent) or the next part of a paused run
    (resume_agent).

    The agent's callbacks fire on worker threads, and Streamlit can only draw
    from the script's own thread. So the worker puts events on a queue and this
    function, on the script thread, takes them off and draws them.
    """
    events: queue.Queue = queue.Queue()
    holder = {}

    def work():
        holder["result"] = start(events.put)

    worker = threading.Thread(target=work, daemon=True)
    worker.start()

    trace = list(earlier_trace)
    with st.status("Looking at the shop's data…", expanded=True) as status:
        while worker.is_alive() or not events.empty():
            try:
                event = events.get(timeout=0.2)
            except queue.Empty:
                continue
            trace.append(event)
            line = describe(event)
            if line:
                st.markdown(line)
        status.update(label="Finished", state="complete", expanded=False)

    result = holder["result"]
    result["question"] = question
    result["trace"] = trace
    # Read the drafts now, so they still display if the files are removed later.
    # A file can already be gone (an eval run or "Reset" empties drafts/), so
    # a missing one is skipped rather than crashing the page.
    result["draft_contents"] = [
        (path, json.loads((ROOT / path).read_text(encoding="utf-8")))
        for path in result["drafts"] if (ROOT / path).exists()
    ]
    return result


def show_draft_details(draft: dict) -> None:
    """The body of one purchase order or promo, saved or still proposed."""
    if draft["type"] == "po":
        st.dataframe(draft["lines"], hide_index=True, width="stretch")
        # The date is today plus the supplier's usual lead time: an estimate.
        usual = (f", from the supplier's usual {draft['lead_time_days']}-day lead time"
                 if "lead_time_days" in draft else "")
        st.write(f"Total **{draft['total_cost']}** · estimated delivery "
                 f"**{draft['expected_delivery_date']}**{usual}. Not confirmed by the supplier.")
    else:
        st.write(f"Price **{draft['normal_price']} → {draft['promo_price']}**, "
                 f"from {draft['start_date']} to {draft['end_date']}. "
                 f"Without a promo about **{draft['expected_unsold_without_promo']}** "
                 f"of {draft['batch_qty']} units would be unsold.")
    st.write(f"Reason: {draft['reason']}")


def decide(result: dict, proposal_id: str, action: str) -> None:
    """Button callback: remember the manager's decision on one proposal."""
    note = st.session_state.get(f"note_{proposal_id}", "").strip()
    # A note only means something with a rejection. An approval takes the
    # proposal exactly as shown, so its note is dropped.
    result["decided"][proposal_id] = {"action": action,
                                      "note": note if action == "reject" else ""}


def undo(result: dict, proposal_id: str) -> None:
    result["decided"].pop(proposal_id, None)


def show_approval_form(result: dict) -> None:
    """The agent is paused. Show each proposal with its own Approve and
    Reject buttons. The agent continues once every proposal has a decision."""
    if result.get("findings"):
        # What the agent found, so the decision is made with the full picture.
        st.markdown(result["findings"].replace("$", "\\$"))

    # Decisions made so far for this pause, kept on the result itself so they
    # survive the re-run that every click causes.
    decided = result.setdefault("decided", {})
    waiting = len(result["pending"]) - len(decided)
    st.info("The agent has paused. Nothing below is saved yet. Decide each proposal with "
            "its own buttons; the agent continues when all of them have a decision. "
            f"Still to decide: {waiting}.")

    # No st.form here on purpose: inside a form, pressing Enter in any note
    # box submitted every proposal at once.
    for proposal in result["pending"]:
        draft, pid = proposal["draft"], proposal["id"]
        with st.container(border=True):
            kind = "Purchase order" if draft["type"] == "po" else "Promo"
            st.markdown(f"**{kind}** · {describe_draft(draft)}")
            show_draft_details(draft)
            if pid in decided:
                choice = decided[pid]
                if choice["action"] == "approve":
                    st.success("You chose: approve as shown.")
                else:
                    st.warning("You chose: reject." + (f" Note: {choice['note']}" if choice["note"] else "")
                               + " The agent acts on this, and shows any revised proposal, once "
                                 "the other proposals are decided too.")
                st.button("Change this decision", key=f"undo_{pid}", on_click=undo, args=(result, pid))
            else:
                st.text_input("Want a change? Type it here, then click \"Reject / request change\"", key=f"note_{pid}",
                              placeholder="e.g. 'order only 60 kg', 'use the other supplier', 'not this week'")
                left, right, _ = st.columns([1, 1, 2])
                left.button("Approve as shown", key=f"approve_{pid}", type="primary", width="stretch",
                            on_click=decide, args=(result, pid, "approve"))
                right.button("Reject / request change", key=f"reject_{pid}", width="stretch",
                             on_click=decide, args=(result, pid, "reject"),
                             help="Rejects this proposal and sends your note to the agent. "
                                  "If the note asks for a change, the agent comes back with a new proposal.")

    if result["pending"] and waiting == 0:
        # Every proposal is decided: hand the decisions over. The next run of
        # the script (see assistant_page) resumes the agent with them.
        st.session_state["pending_decisions"] = dict(decided)
        st.rerun()


# What each saved file's status means, in the manager's words.
STATUS_LABELS = {"draft": "Draft", "approved": "Approved", "rejected": "Rejected"}


def show_result(result: dict) -> None:
    st.subheader(result["question"])
    if result["status"] in ("step_limit", "budget", "loop"):
        st.warning(result["answer"])
    elif result["status"] == "error":
        st.error(result["answer"])
    elif result["status"] == "waiting_approval":
        show_approval_form(result)
    else:
        # "$" would start a LaTeX formula in Streamlit markdown, so escape it.
        st.markdown(result["answer"].replace("$", "\\$"))

    a, b, c, d, e = st.columns(5)
    a.metric("Steps", result["steps"])
    b.metric("Tool calls", result["tool_calls"])
    c.metric("Tokens", f"{result['tokens']:,}")
    d.metric("Est. cost", f"{result.get('cost_usd', 0):.3f}",
             help="An estimate in US dollars: tokens times the prices set in .env. "
                  "Through the local gateway nothing is billed per question.")
    e.metric("Time", f"{result['latency_ms'] / 1000:.1f} s",
             help="Time the agent worked. Time you spent deciding is not counted.")

    st.markdown("#### Orders and promos from this question")
    if not result["draft_contents"]:
        st.caption("Nothing has been saved for this question"
                   + (" yet." if result["status"] == "waiting_approval" else "."))
    for path, draft in result["draft_contents"]:
        label = STATUS_LABELS.get(draft["status"], draft["status"])
        if draft["type"] == "po":
            title = f"{label} · Purchase order · {draft['supplier']} · total {draft['total_cost']}"
        else:
            title = (f"{label} · Promo · {draft['item']} batch #{draft['batch_id']} · "
                     f"{draft['discount_pct']}% off")
        with st.expander(title):
            show_draft_details(draft)
            if draft.get("manager_note"):
                st.write(f"Your note: {draft['manager_note']}")
            if draft["status"] == "approved" and draft["type"] == "promo":
                effect = f"Approved: the discount is in force (promo #{draft['promo_id']})."
            elif draft["status"] == "approved":
                effect = ("Approved. This demo has no supplier system, so sending the "
                          "order is still a manual step.")
            elif draft["status"] == "rejected":
                effect = "Rejected: nothing was ordered or changed."
            else:
                effect = "Draft only: nothing has been ordered or changed."
            st.caption(f"File: {path}. {effect}")

    with st.expander(f"Trace: every step of this run ({result['trace_path']})"):
        rows = []
        for event in result["trace"]:
            if event["type"] == "model_call":
                asked = ("final answer" if event["requested"] == "final"
                         else ", ".join(c["tool"] for c in event["requested"]))
                rows.append({"step": event["step"], "kind": "model", "what": asked,
                             "tokens in": event["input_tokens"], "tokens out": event["output_tokens"],
                             "cost": event.get("cost_usd"),
                             "ms": event["latency_ms"], "result": event.get("error") or ""})
            elif event["type"] == "tool_call":
                rows.append({"step": event["step"], "kind": "tool",
                             "what": f"{event['tool']} {json.dumps(event['args'])}",
                             "tokens in": None, "tokens out": None,
                             "ms": event["latency_ms"], "result": event["result_preview"]})
            elif event["type"] == "approval_request":
                rows.append({"step": event["step"], "kind": "paused",
                             "what": f"{event['tool']} {json.dumps(event['args'])}",
                             "tokens in": None, "tokens out": None, "ms": None,
                             "result": "waiting for the manager"})
            elif event["type"] == "guard":
                rows.append({"step": event["step"], "kind": "guard",
                             "what": event["guard"] + (f": {event['tool']}" if event.get("tool") else ""),
                             "tokens in": None, "tokens out": None, "ms": None,
                             "result": event.get("detail", "")})
            elif event["type"] == "approval":
                rows.append({"step": event["step"], "kind": "manager", "what": event["item"],
                             "tokens in": None, "tokens out": None, "ms": None,
                             "result": event["decision"] + (f": {event['note']}" if event["note"] else "")})
        st.dataframe(rows, hide_index=True, width="stretch")


# ------------------------------------------------------------------ pages

def load_shop() -> tuple[list[dict], list[dict], str | None]:
    """Stock items, batches expiring within 3 days, and an error message if any.
    Read straight from the database: no model call."""
    stock = get_stock()
    expiring = get_expiring_batches(3)
    error = stock.get("error") or expiring.get("error")
    return stock.get("items", []), expiring.get("batches", []), error


def stock_rows(items: list[dict]) -> list[dict]:
    return [{"item": i["item"], "stock": f"{i['qty']} {i['unit']}",
             "on order": f"{i['on_order']} {i['unit']}" if i.get("on_order") else "",
             "per day": i["avg_daily_sales"],
             "days left": i["days_of_stock_left"], "low": "LOW" if i["below_reorder_level"] else ""}
            for i in items]


def promo_text(batch: dict) -> str:
    """'30% until 12-06' when the batch's item is already discounted today."""
    promo = batch.get("active_promo")
    return f"{promo['discount_pct']}% until {promo['end_date'][5:]}" if promo else ""


ORDER_QUESTION = "What should I order this week? Prepare the purchase order drafts."
DISCOUNT_QUESTION = ("What is about to go to waste? Prepare a discount promo draft "
                     "for each batch that will not sell before it expires.")


def queue_question(question: str) -> None:
    st.session_state["pending_question"] = question


def assistant_page() -> None:
    st.title("Shop Operations Agent")
    st.caption("Ask what to order or what is about to go to waste. "
               "You get a recommendation with reasons, and proposals to approve or reject.")

    main, _ = st.columns([3, 1])  # keeps the text lines a readable width
    with main:
        # Set by a "Prepare ... drafts" button under the previous answer.
        question = st.session_state.pop("pending_question", None)
        # Set by the approval form once every proposal has a decision.
        decisions = st.session_state.pop("pending_decisions", None)
        with st.form("ask", clear_on_submit=False):
            typed = st.text_input("Your question", placeholder="What should I order this week?")
            if st.form_submit_button("Ask", type="primary") and typed.strip():
                question = typed.strip()

        st.caption("Or try one of these:")
        for column, example in zip(st.columns(2) + st.columns(2), EXAMPLES):
            if column.button(example, width="stretch"):
                question = example

        if question:
            max_steps, approval = st.session_state["max_steps"], st.session_state["approval"]
            st.session_state["result"] = run_with_live_steps(
                lambda on_event: run_agent(question, max_steps=max_steps, on_event=on_event,
                                           approval=approval),
                question, earlier_trace=[])
        elif decisions and st.session_state.get("result", {}).get("status") == "waiting_approval":
            paused = st.session_state["result"]
            st.session_state["result"] = run_with_live_steps(
                lambda on_event: resume_agent(paused["run_id"], decisions, on_event=on_event),
                paused["question"], earlier_trace=paused["trace"])

        if "result" in st.session_state:
            result = st.session_state["result"]
            st.divider()
            show_result(result)

            # Next step after an answer: one click to get the matching drafts.
            # Each button shows only when it fits the answer and the drafts do
            # not exist yet. A button stores its question; the next run of the
            # script asks it.
            kinds = {draft["type"] for _, draft in result["draft_contents"]}
            if result["status"] == "ok":
                # After an answer about stock, with no purchase orders yet.
                if "get_stock" in result["tools_used"] and "po" not in kinds:
                    st.button("Prepare purchase order drafts", type="primary",
                              on_click=queue_question, args=(ORDER_QUESTION,),
                              help="Asks the agent what to order and writes purchase order "
                                   "drafts for review.")
                # After an answer about expiring batches, with no promos yet,
                # and only if some batch is at risk and not already discounted.
                at_risk = [b for b in get_expiring_batches(3).get("batches", [])
                           if b["waste_risk"] and not b.get("active_promo")]
                if ("get_expiring_batches" in result["tools_used"] and "promo" not in kinds
                        and at_risk):
                    st.button("Prepare discount drafts", type="primary",
                              on_click=queue_question, args=(DISCOUNT_QUESTION,),
                              help="Asks the agent to write a discount promo draft for each "
                                   "batch that will not sell before it expires.")


def order_lines_text(order: dict) -> str:
    return ", ".join(f"{line['qty']} {line['unit']} {line['item']}" for line in order["lines"])


def decide_waiting_run(run_id: str, action: str) -> None:
    """Give the same answer to every proposal of a waiting run and let the
    agent finish. Used by the Orders page for runs from an earlier session."""
    run = next((r for r in list_waiting() if r["run_id"] == run_id), None)
    if run is None:
        st.session_state["orders_message"] = ("warning", "That run was already answered.")
        return
    decisions = {p["id"]: {"action": action, "note": ""} for p in run["pending"]}
    with st.spinner("The agent is finishing this run…"):
        result = resume_agent(run_id, decisions)
        # A rejected proposal can come back revised. From this page a second
        # round gets the same answer; it stops after three rounds.
        rounds = 0
        while result["status"] == "waiting_approval" and rounds < 3:
            rounds += 1
            result = resume_agent(result["run_id"], {
                p["id"]: {"action": action, "note": ""} for p in result["pending"]})
    st.session_state["orders_message"] = ("info", result["answer"] or "Done.")
    # The Ask page may still show this run as waiting; clear it.
    if st.session_state.get("result", {}).get("run_id") == run_id:
        st.session_state.pop("result", None)


def close_and_report(order_id: int, delivered: bool) -> None:
    outcome = close_order(order_id, delivered)
    if "error" in outcome:
        st.session_state["orders_message"] = ("warning", outcome["error"])
    elif delivered:
        st.session_state["orders_message"] = (
            "success", f"Order #{order_id} marked delivered. Its items were added to stock.")
    else:
        st.session_state["orders_message"] = (
            "info", f"Order #{order_id} cancelled. Stock was not changed.")


def orders_page() -> None:
    """Every order in one place: waiting for a decision, on the way, and
    finished. No model call, except when a waiting run is answered."""
    st.title("Orders")
    st.caption("What is waiting for your decision, what is on the way, and what has arrived. "
               "The agent sees the orders that are on the way, so it does not order them twice.")
    main, _ = st.columns([3, 1])
    with main:
        kind, text = st.session_state.pop("orders_message", (None, None))
        if kind:
            getattr(st, kind)(text.replace("$", "\\$"))

        orders = list_orders()
        if isinstance(orders, dict):  # safe_tool turned a failure into {"error": ...}
            st.error(orders["error"])
            orders = []
        waiting = list_waiting()
        open_orders = [o for o in orders if o["status"] == "on_order"]
        closed = [o for o in orders if o["status"] != "on_order"]
        a, b, c = st.columns(3)
        a.metric("Waiting for your decision", sum(len(r["pending"]) for r in waiting))
        b.metric("On the way", len(open_orders))
        c.metric("Overdue", sum(o["overdue"] for o in open_orders))

        st.markdown("#### Waiting for your decision")
        if not waiting:
            st.caption("No proposal is waiting.")
        for run in waiting:
            with st.container(border=True):
                st.markdown(f"**Question:** {run['question']}")
                st.caption(f"Asked {run['saved_at']} UTC. Saved on disk, so it is still here "
                           "after a restart.")
                for proposal in run["pending"]:
                    draft = proposal["draft"]
                    st.markdown(f"- {describe_draft(draft)}  \n  _Reason: {draft['reason']}_"
                                .replace("$", "\\$"))
                yes, no, _ = st.columns([1, 1, 2])
                yes.button("Approve all", key=f"approve_{run['run_id']}", type="primary",
                           on_click=decide_waiting_run, args=(run["run_id"], "approve"))
                no.button("Reject all", key=f"reject_{run['run_id']}",
                          on_click=decide_waiting_run, args=(run["run_id"], "reject"))

        st.markdown("#### On the way")
        if not open_orders:
            st.caption("Nothing is on order. An order appears here when you approve a "
                       "purchase order proposal.")
        for order in open_orders:
            with st.container(border=True):
                due = order["days_until_expected"]
                when = (f":red[**overdue by {-due} day(s)**]" if order["overdue"]
                        else "due today" if due == 0 else f"in {due} day(s)")
                st.markdown(f"**Order #{order['order_id']}** · {order['supplier']} · "
                            f"{order_lines_text(order)}")
                st.caption(f"Approved {order['approved_at'][:10]}. Estimated delivery "
                           f"{order['expected_delivery_date']} ({when}). "
                           f"Total {order['total_cost']}.")
                yes, no, _ = st.columns([1, 1, 2])
                yes.button("Mark as delivered", key=f"delivered_{order['order_id']}",
                           type="primary", on_click=close_and_report,
                           args=(order["order_id"], True),
                           help="The goods arrived. Adds the quantities to stock.")
                no.button("Cancel order", key=f"cancel_{order['order_id']}",
                          on_click=close_and_report, args=(order["order_id"], False),
                          help="The order will not arrive. Stock is not changed.")

        st.markdown("#### Delivered and cancelled")
        if closed:
            st.dataframe(
                [{"order": f"#{o['order_id']}", "supplier": o["supplier"],
                  "items": order_lines_text(o), "status": o["status"],
                  "approved": o["approved_at"][:10], "closed": (o.get("closed_at") or "")[:10],
                  "total": o["total_cost"]} for o in reversed(closed)],
                hide_index=True, width="stretch")
        else:
            st.caption("No order has been delivered or cancelled yet.")


def attention_page() -> None:
    """A short summary of what needs attention. No model call."""
    st.title("Needs attention today")
    st.caption("These numbers come straight from the database, so you can check "
               "the agent's answer against them. Full tables: Shop data.")
    items, batches, error = load_shop()
    if error:
        st.error(error)
    low = [i for i in items if i["below_reorder_level"]]
    at_risk = [b for b in batches if b["waste_risk"]]

    main, _ = st.columns([3, 1])
    with main:
        a, b = st.columns(2)
        a.metric("Low on stock", len(low))
        b.metric("Batches at risk of waste", len(at_risk))

        st.markdown("#### Below reorder level")
        if low:
            st.dataframe(stock_rows(low), hide_index=True, width="stretch",
                         column_order=["item", "stock", "on order", "per day", "days left"])
        else:
            st.caption("Nothing is below its reorder level.")

        st.markdown("#### Will not sell before expiry")
        if at_risk:
            st.dataframe(
                [{"batch": f"#{b['batch_id']} {b['item']}", "qty": b["qty"],
                  "expires": b["expiry_date"][5:], "unsold": b["expected_unsold"],
                  "discount now": promo_text(b)} for b in at_risk],
                hide_index=True, width="stretch",
            )
        else:
            st.caption("Every batch expiring soon is expected to sell in time.")


def shop_page() -> None:
    st.title("Shop data")
    st.caption("Read straight from the shop database. The agent sees the same numbers.")
    items, batches, error = load_shop()
    if error:
        st.error(error)

    st.markdown("#### The shop right now")
    st.dataframe(stock_rows(items), hide_index=True, width="stretch", height=562)

    st.markdown("#### Expiring within 3 days")
    st.dataframe(
        [{"batch": f"#{b['batch_id']}", "item": b["item"], "qty": b["qty"],
          "expires": b["expiry_date"],
          "expected to sell before expiry": b["expected_to_sell_before_expiry"],
          "expected unsold": b["expected_unsold"],
          "at risk": "YES" if b["waste_risk"] else "",
          "discount now": promo_text(b)}
         for b in batches],
        hide_index=True, width="stretch",
    )


def settings_page() -> None:
    st.title("Settings")
    column, _ = st.columns([1, 2])
    with column:
        # Streamlit forgets a widget's value when you leave its page. So the
        # real value lives in session_state["max_steps"]: it is copied into
        # the widget before drawing, and copied back when the user changes it.
        def save_step_limit():
            st.session_state["max_steps"] = int(st.session_state["step_limit_input"])

        st.session_state["step_limit_input"] = st.session_state["max_steps"]
        st.number_input("Step limit", min_value=1, max_value=60, key="step_limit_input",
                        on_change=save_step_limit,
                        help="The agent stops after this many graph steps.")

        # Same pattern for the approval switch.
        def save_approval():
            st.session_state["approval"] = st.session_state["approval_input"]

        st.session_state["approval_input"] = st.session_state["approval"]
        st.toggle("Ask me before saving an order or promo", key="approval_input",
                  on_change=save_approval,
                  help="On: the agent pauses and shows each purchase order and promo for "
                       "you to approve or reject. An approved promo really starts. "
                       "Off: it writes plain draft files and changes nothing.")

        st.divider()
        if st.button("Reset demo data", help="Rebuild the mock shop database with today's dates"):
            seed()
            st.session_state.pop("result", None)
            st.toast("Demo data rebuilt")
        st.caption("Rebuilds the mock shop database with today's dates and clears the last answer.")


# ------------------------------------------------------------------ app

st.session_state.setdefault("max_steps", DEFAULT_MAX_STEPS)
st.session_state.setdefault("approval", True)

# st.navigation draws the page list in the sidebar and returns the chosen page.
page = st.navigation([
    st.Page(assistant_page, title="Ask the agent", icon=":material/chat:", default=True),
    st.Page(orders_page, title="Orders", icon=":material/local_shipping:", url_path="orders"),
    st.Page(attention_page, title="Needs attention", icon=":material/notifications:",
            url_path="needs-attention"),
    st.Page(shop_page, title="Shop data", icon=":material/inventory_2:", url_path="shop-data"),
    st.Page(settings_page, title="Settings", icon=":material/settings:", url_path="settings"),
])

with st.sidebar:
    st.caption("The agent reads the shop database and proposes orders and promos. "
               "Nothing is saved as approved, and no promo starts, without your click. "
               "It cannot place orders or edit records itself.")

page.run()
