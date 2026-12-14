"""Streamlit page: action items from every meeting's notes, plus a Settings tab.

Start: .venv/bin/streamlit run standup_copilot/presentation/web.py
Thin by design: widgets are wired to presentation/di builders and the pure
helpers in web_helpers; there is no business logic here."""
import hashlib
import sys
from datetime import date, time, timedelta
from pathlib import Path

# `streamlit run` puts this file's folder on sys.path, not the project root.
_PROJECT_ROOT = str(Path(__file__).resolve().parents[2])
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

import streamlit as st  # noqa: E402

from standup_copilot.domain.entities.account import Account  # noqa: E402
from standup_copilot.domain.entities.brief import FLAG_LABELS  # noqa: E402
from standup_copilot.domain.entities.health import STATUS_LABELS  # noqa: E402
from standup_copilot.domain.rules.health import signal_text  # noqa: E402
from standup_copilot.presentation import di, paths  # noqa: E402
from standup_copilot.presentation import web_helpers as wh  # noqa: E402
from standup_copilot.presentation.ingest_lock import ingest_lock  # noqa: E402

SPINNER = "Reading new notes and updating the trackers… (10–100 s per meeting)"
SIGN_IN_SPINNER = "Finish signing in in the browser tab that just opened…"
SIGN_IN_HINT = "Reconnect the account in Settings, or connect one with \"Sign in with Google\"."
NO_ACCOUNTS = "No Gmail account connected. Enter your email below and sign in with Google."
NO_ACCOUNTS_HINT = "No Gmail account connected yet: add one in the Settings tab."
INGEST_BUSY = "Another ingest is running (e.g. the scheduled job). Try again in a minute."
DEFAULT_DAYS = 14
MIGRATED = "accounts_migrated"
NOTICE = "notice"
SETTINGS_NOTICE = "settings_notice"
ITEMS_NOTICE = "items_notice"
REMINDER_NOTICE = "reminder_notice"


# ---------- data loading ----------

def _load_accounts() -> list[Account]:
    """Legacy-token migration (may use the network) runs on a session's first render
    only; Streamlit reruns just read the account store."""
    first = not st.session_state.get(MIGRATED, False)
    accounts = di.list_accounts(migrate=first)
    st.session_state[MIGRATED] = True
    return accounts


def _load_items() -> list[dict]:
    """Every tracker item across meetings; an unreadable tracker is reported, not fatal."""
    meetings_dir = paths.meetings_dir()
    by_meeting = {}
    for slug in wh.list_meetings(meetings_dir):
        try:
            by_meeting[slug] = di.build_list_items(
                meetings_dir / f"{slug}.db").execute(open_only=False)
        except Exception as e:  # corrupt or locked db: show, never crash the page
            st.error(f"Could not read the tracker for `{slug}`: {e}")
    rows = wh.item_rows(by_meeting)
    try:
        dates = di.meeting_dates()
    except Exception:  # no ledger yet: nothing can be stuck
        dates = {}
    return wh.mark_stuck(rows, dates)


# ---------- action items tab ----------

def _fetch(engine: str) -> None:
    with ingest_lock(paths.ingest_lock_path()) as acquired:
        if not acquired:
            st.info(INGEST_BUSY)
            return
        with st.spinner(SPINNER):
            try:
                # Streamlit can't host the browser consent flow: never interactive here.
                report = di.build_ingest(engine, None).execute(None)
            except di.GoogleAuthError as e:
                st.warning(f"{e}\n\n{SIGN_IN_HINT}")
                return
            except Exception as e:  # show, never crash the page
                st.error(f"error: {e}")
                return
    st.session_state["ingest_report"] = report
    _sort_new_meetings()


def _sort_new_meetings() -> None:
    """New meeting series get a project suggestion right away (best effort)."""
    try:
        if not di.unsorted_series():
            return
        with st.spinner("Sorting new meetings into projects…"):
            report = di.suggest_projects(only_new=True)
    except Exception as e:  # gateway down, broken file: the fetch itself still worked
        st.warning(f"Could not sort new meetings into projects: {e}")
        return
    if report.suggested:
        st.session_state[PROJECTS_NOTICE] = (
            f"{len(report.suggested)} new meeting(s) were placed in projects. "
            "Check them, then save.")


def _fetch_section(engine: str, accounts: list[Account]) -> None:
    row = st.container(horizontal=True, vertical_alignment="center")
    clicked = row.button("Fetch latest notes", key="fetch", type="primary",
                         icon=":material/sync:")
    if not accounts:
        row.caption(NO_ACCOUNTS_HINT)
    if clicked:
        _fetch(engine)
    report = st.session_state.get("ingest_report")
    if report is None:
        return
    row.markdown(f"**{wh.ingest_summary(report)}**")
    problems = wh.problem_rows(report, {a.key: a.email for a in accounts})
    if problems:
        with st.expander(f"{len(problems)} email(s) need attention"):
            st.dataframe(problems, hide_index=True, alt="Emails that failed or are pending",
                         column_config={"email": st.column_config.LinkColumn(
                             "email", display_text="open in Gmail")})


ALL_PROJECTS = "All projects"


def _my_names(settings: dict[str, str], accounts: list[Account]) -> list[str]:
    """Saved names, else a guess from the connected addresses."""
    saved = settings.get(di.MY_NAMES_SETTING, "")
    names = [n.strip() for n in saved.split(",") if n.strip()]
    return names or wh.names_from_emails([a.email for a in accounts])


def _filters(rows: list[dict], my_names: list[str]) -> dict:
    today = date.today()
    first = st.container(horizontal=True, vertical_alignment="bottom")
    owners = first.multiselect("Owner", wh.item_owners(rows), key="f_owner",
                               placeholder="All owners")
    today_only = st.session_state.get("f_today", False)
    picked = first.date_input("Date", (today - timedelta(days=DEFAULT_DAYS), today),
                              key="f_dates", disabled=today_only)
    second = st.container(horizontal=True, vertical_alignment="center")
    order = second.segmented_control("Sort by date", ["Newest first", "Oldest first"],
                                     default="Newest first", key="f_sort",
                                     label_visibility="collapsed")
    second.toggle("Today only", key="f_today", help="Items from today's meetings")
    mine_only = second.toggle("My tasks only", key="f_mine", value=False,
                              disabled=not my_names,
                              help=f"Owner contains: {', '.join(my_names)}" if my_names
                              else "Set your name in Settings")
    open_only = second.toggle("Open only", key="f_open")
    stuck_only = second.toggle("Stuck only", key="f_stuck",
                               help="Open, and not mentioned in the last 5+ standups")
    start, end = (tuple(picked) + (None, None))[:2] if isinstance(picked, (tuple, list)) \
        else (picked, picked)
    if today_only:
        start = end = today
    return dict(owners=owners, start=start, end=end, open_only=open_only,
                newest_first=order != "Oldest first",
                mine=my_names if mine_only else (), stuck_only=stuck_only)


def _load_projects() -> dict:
    """Saved project assignments; a broken file is reported and treated as empty."""
    try:
        return di.load_projects()
    except Exception as e:  # show, never crash the page
        st.warning(f"Could not read your project list: {e}")
        return {}


def _items_section(my_names: list[str], assignments: dict) -> None:
    rows = wh.mark_mine(_load_items(), my_names)
    if not rows:
        st.info("No action items yet. Connect Gmail in Settings, then fetch the latest notes.")
        return
    choices = wh.project_choices(rows, assignments)
    labels = {key: label for key, label, _ in choices}
    members = {key: series for key, _, series in choices}
    project = st.selectbox("Project", list(labels) + [ALL_PROJECTS], key="f_project",
                           format_func=lambda k: labels.get(k, k),
                           help="Latest activity first. A project's standups and client "
                                "meetings are shown together (Settings › Projects).")
    one = project != ALL_PROJECTS
    in_view = [r for r in rows if r["meeting"] in members[project]] if one else rows
    st.subheader(labels[project] if one else ALL_PROJECTS)
    shown = wh.mine_first_rows(wh.filter_item_rows(in_view, **_filters(in_view, my_names)))
    yours = sum(r["yours"] for r in shown)
    st.caption(f"{len(shown)} of {len(in_view)} items · {yours} yours, shown first"
               if my_names else f"{len(shown)} of {len(in_view)} items · set your name in "
               "Settings to see yours first")
    if not shown:
        st.info("No items match these filters.")
        return
    # Only people from this project (all projects: everyone in view).
    _editor(shown, wh.item_owners(in_view),
            show_meeting=not one or len(members[project]) > 1)


def _save_edits(edits: list[dict], editor_key: str) -> None:
    saved, errors = 0, []
    for e in edits:
        try:
            saved += di.edit_item(e["meeting"], e["id"], e["owners"], e["due"], e["state"])
        except Exception as ex:  # show, never crash the page
            errors.append(f"{e['item']}: {ex}")
    for message in errors:
        st.error(f"Could not save {message}")
    if not errors:
        st.session_state.pop(editor_key, None)  # drop the applied edits
        st.session_state[ITEMS_NOTICE] = f"Saved {saved} change(s)."
        st.rerun()


def _editor(shown: list[dict], people: list[str], show_meeting: bool) -> None:
    """Editable owners / due / state; everything else is read-only. The key follows
    the rows on screen, so pending edits never land on a different item."""
    notice = st.session_state.pop(ITEMS_NOTICE, None)
    if notice:
        st.success(notice)
    identity = "|".join(f"{r['meeting']}:{r['id']}" for r in shown)
    key = f"items-{hashlib.sha1(identity.encode()).hexdigest()[:10]}"
    columns = ["date"] + (["meeting"] if show_meeting else []) + [
        "yours", "type", "owners", "item", "due", "state", "agent says done", "closed",
        "closed by", "said", "stuck", "first seen"]
    edited = st.data_editor(
        shown, hide_index=True, key=key, column_order=columns,
        disabled=[c for c in columns if c not in wh.EDITABLE],
        alt="Action items from meeting notes; owners, due date and state are editable",
        column_config={
            "date": st.column_config.DateColumn("date", help="Last meeting it came up in"),
            "first seen": st.column_config.DateColumn("first seen"),
            "item": st.column_config.TextColumn("item", width="large"),
            "owners": st.column_config.MultiselectColumn(
                "owners", options=[p for p in people if p != wh.UNASSIGNED],
                accept_new_options=True, help="Add or remove people"),
            "due": st.column_config.DateColumn("due", help="Clear it for no due date"),
            "closed": st.column_config.DateColumn(
                "closed", help="When it was marked done or ignored"),
            "closed by": st.column_config.TextColumn(
                "closed by", help="agent: a meeting said it was done · you: set by hand"),
            "said": st.column_config.TextColumn(
                "said", width="medium", help="What was said in the meeting that closed it"),
            "yours": st.column_config.CheckboxColumn(
                "yours", help="Owner matches your names in Settings"),
            "stuck": st.column_config.CheckboxColumn(
                "stuck", help="Open, and not mentioned in the last 5+ standups"),
            "agent says done": st.column_config.TextColumn(
                "agent says done", width="medium",
                help="The agent heard this was done; confirm it on the Today tab"),
            "state": st.column_config.SelectboxColumn(
                "state", options=list(wh.STATE_FROM_LABEL), required=True)})
    edits = wh.pending_edits(shown, edited)
    if st.button(f"Save {len(edits)} change(s)" if edits else "No changes to save",
                 key="save_items", type="primary", disabled=not edits,
                 icon=":material/save:"):
        _save_edits(edits, key)


# ---------- settings tab ----------

def _connect(email: str) -> None:
    with st.spinner(SIGN_IN_SPINNER):
        try:
            account = di.connect_account(email)
        except di.ConnectError as e:
            st.error(f"Could not connect {email}: {e}")
            return
        except Exception as e:  # show, never crash the page
            st.error(f"error: {e}")
            return
    st.session_state[NOTICE] = f"Connected {account.email}."
    st.rerun()


def _disconnect(account: Account) -> None:
    with ingest_lock(paths.ingest_lock_path()) as acquired:
        if not acquired:
            st.info(INGEST_BUSY)
            return
        try:
            di.disconnect_account(account.key)
        except Exception as e:  # show, never crash the page
            st.error(f"error: {e}")
            return
    st.session_state[NOTICE] = f"Disconnected {account.email}."
    st.rerun()


def _account_row(account: Account) -> None:
    row = st.container(horizontal=True, vertical_alignment="center")
    status = "ok" if account.status == "ok" else "needs sign-in"
    row.markdown(f"**{account.email}** · {status} · last fetched "
                 f"{wh.account_rows([account])[0]['last fetched']}")
    if account.status == "needs_sign_in" and row.button(
            "Reconnect", key=f"reconnect-{account.key}"):
        _connect(account.email)
    if row.button("Disconnect", key=f"disconnect-{account.key}"):
        _disconnect(account)
    if account.last_error:
        st.caption(account.last_error)


def _accounts_section(accounts: list[Account]) -> None:
    st.subheader("Gmail accounts")
    notice = st.session_state.pop(NOTICE, None)
    if notice:
        st.success(notice)
    if not accounts:
        st.info(NO_ACCOUNTS)
    for account in accounts:
        _account_row(account)
    # A form commits the typed address with the click (no lost first click).
    with st.form("connect", border=False):
        row = st.container(horizontal=True, vertical_alignment="bottom")
        email = row.text_input("Gmail address", key="connect_email",
                               placeholder="you@example.com")
        submitted = row.form_submit_button("Sign in with Google", key="signin")
    if submitted and email.strip():
        _connect(email.strip())


PROJECTS_NOTICE = "projects_notice"


def _projects_section(assignments: dict) -> None:
    st.subheader("Projects")
    st.caption("A project groups its standups, client meetings and demos. 1:1s and general "
               "meetings are \"not a project\": their items still show, but they get no "
               "health score. The AI suggests; nothing counts as confirmed until you save.")
    notice = st.session_state.pop(PROJECTS_NOTICE, None)
    if notice:
        st.success(notice)
    series = wh.list_meetings(paths.meetings_dir())
    if not series:
        st.info("No meetings yet: fetch some notes first.")
        return
    rows = wh.project_rows(series, assignments)
    unsorted = sum(r["status"] == "not sorted" for r in rows)
    if st.button(f"Suggest projects for {unsorted} new meeting(s)" if unsorted
                 else "Suggest again for unconfirmed meetings",
                 key="p_suggest", icon=":material/auto_awesome:"):
        with st.spinner("Reading the meetings…"):
            try:
                report = di.suggest_projects(only_new=bool(unsorted))
            except Exception as e:  # gateway down etc.: show, never crash the page
                st.error(f"Could not suggest projects: {e}")
                return
        st.session_state[PROJECTS_NOTICE] = (
            f"{len(report.suggested)} suggestion(s). Check them below, then save."
            + (f" No suggestion for: {', '.join(report.skipped)}." if report.skipped else ""))
        st.rerun()
    names = sorted({r["project"] for r in rows if r["project"]}, key=str.casefold)
    edited = st.data_editor(
        rows, hide_index=True, key="p_table", disabled=["title", "status", "why"],
        column_order=["title", "project", "not a project", "status", "why"],
        alt="Meeting series and the project each belongs to",
        column_config={
            "title": st.column_config.TextColumn("meeting"),
            "project": st.column_config.TextColumn(
                "project", help="Same name = same project. Existing: " + (
                    ", ".join(names) or "none yet"), max_chars=60),
            "not a project": st.column_config.CheckboxColumn(
                "not a project", help="1:1s, training, general meetings"),
            "why": st.column_config.TextColumn("why (AI)", width="large")})
    if st.button("Save and confirm", key="p_save", type="primary", icon=":material/check:"):
        try:
            di.save_projects(wh.assignments_from_rows(edited, assignments))
        except Exception as e:  # bad name or unwritable file: show, never crash
            st.error(f"Could not save projects: {e}")
            return
        st.session_state[PROJECTS_NOTICE] = "Projects saved."
        st.rerun()


def _reminders_section(settings: dict[str, str], accounts: list[Account]) -> None:
    st.subheader("Reminders")
    st.caption("A weekday morning email of your overdue, due-soon, stuck and new items, and "
               "a brief ~10 min before each tracked meeting on your calendar. Sent from your "
               "connected Gmail to yourself only. Needs the scheduled job (README › Reminders).")
    notice = st.session_state.pop(REMINDER_NOTICE, None)
    if notice:
        st.success(notice)
    if not accounts:
        st.info("Connect a Gmail account above first.")
        return
    for account in accounts:
        try:
            ready = di.reminders_ready(account)
        except Exception:  # unreadable token: treat as not ready
            ready = False
        if not ready:
            row = st.container(horizontal=True, vertical_alignment="center")
            row.warning(f"{account.email}: Reconnect to allow sending email and reading "
                        "your calendar.", icon=":material/lock:")
            if row.button("Reconnect", key=f"remind-reconnect-{account.key}"):
                _connect(account.email)
    emails = [a.email for a in accounts]
    current = di.reminder_recipient(accounts)
    try:
        at = time.fromisoformat(settings.get(di.DIGEST_TIME) or di.DEFAULT_DIGEST_TIME)
    except ValueError:
        at = time.fromisoformat(di.DEFAULT_DIGEST_TIME)
    with st.form("reminders"):
        to = st.selectbox("Send reminders to", emails, index=emails.index(current), key="r_to")
        row = st.container(horizontal=True, vertical_alignment="bottom")
        when = row.time_input("Digest time (weekdays)", at, key="r_time", step=900)
        digest_on = row.toggle("Morning digest", settings.get(di.DIGEST_ON) != "off",
                               key="r_digest")
        brief_on = row.toggle("Pre-standup brief", settings.get(di.BRIEF_ON) != "off",
                              key="r_brief")
        saved = st.form_submit_button("Save reminders", key="r_save")
    if saved:
        try:
            di.save_settings({di.REMINDER_TO: to, di.DIGEST_TIME: when.strftime("%H:%M"),
                              di.DIGEST_ON: "on" if digest_on else "off",
                              di.BRIEF_ON: "on" if brief_on else "off"})
        except Exception as e:  # show, never crash the page
            st.error(f"Could not save reminders: {e}")
            return
        st.session_state[REMINDER_NOTICE] = "Reminders saved."
        st.rerun()
    if st.button("Send test digest now", key="r_test", icon=":material/outgoing_mail:"):
        with st.spinner("Sending…"):
            try:
                run = di.run_reminders(test_digest=True)
            except Exception as e:  # show, never crash the page
                st.error(f"Could not send: {e}")
                return
        if run.digest == "sent":
            st.success(f"Test digest sent to {current}.")
        for problem in run.problems:
            st.warning(problem)


def _gateway_section(settings: dict[str, str], emails: list[str]) -> None:
    st.subheader("Model gateway (SubAPI) and preferences")
    st.caption("Any OpenAI-compatible gateway. Saved to this project's `.env`, "
               "used by the page, the CLI and the scheduled job.")
    notice = st.session_state.pop(SETTINGS_NOTICE, None)
    if notice:
        st.success(notice)
    engines = sorted(di.ENGINES)
    with st.form("settings"):
        url = st.text_input("Gateway URL", settings.get(di.GATEWAY_URL, ""),
                            key="s_url", placeholder="http://127.0.0.1:8787/v1")
        key = st.text_input("API key", key="s_key", type="password",
                            placeholder="saved — leave blank to keep" if settings.get(
                                "api_key_set") else "not set")
        model = st.text_input("Model", settings.get(di.GATEWAY_MODEL, ""),
                              key="s_model", placeholder="claude")
        engine = st.segmented_control(
            "Engine", engines, key="s_engine", required=True,
            default=settings.get(di.ENGINE_SETTING) or di.DEFAULT_ENGINE)
        title = st.text_input(
            "Only meetings whose title contains", settings.get(di.TITLE_FILTER_SETTING, ""),
            key="s_title", placeholder="blank = every Gemini notes email",
            help="Comma-separated, case-insensitive, e.g. standup, sync")
        names = st.text_input(
            "Your name in meeting notes", settings.get(di.MY_NAMES_SETTING, ""), key="s_names",
            placeholder=", ".join(wh.names_from_emails(emails)) or "e.g. Sam Lee",
            help="Used by \"My tasks only\". Comma-separate spellings, e.g. Sam Lee, Sam L. "
                 "Blank = guessed from your Gmail address.")
        saved = st.form_submit_button("Save", key="s_save", type="primary")
    if saved:
        values = {di.GATEWAY_URL: url, di.GATEWAY_MODEL: model,
                  di.ENGINE_SETTING: engine or "", di.TITLE_FILTER_SETTING: title,
                  di.MY_NAMES_SETTING: names}
        if key.strip():
            values[di.GATEWAY_KEY] = key
        try:
            di.save_settings(values)
        except Exception as e:  # show, never crash the page
            st.error(f"Could not save settings: {e}")
            return
        st.session_state[SETTINGS_NOTICE] = "Settings saved."
        st.session_state.pop("s_key", None)  # never keep the key in the box
        st.rerun()
    if st.button("Test connection", key="s_test", icon=":material/network_check:"):
        with st.spinner("Asking the gateway…"):
            try:
                answered = di.check_gateway()
            except Exception as e:  # show, never crash the page
                st.error(f"Gateway did not answer: {e}")
            else:
                st.success(f"Gateway OK — model {answered} answered.")


# ---------- ask (research agent) ----------

EXAMPLE_QUESTIONS = (
    "Why is the payments launch late?",
    "Which database is the reporting service using?",
    "What has slipped more than once?",
)
_STEP_LABELS = {
    "list_meetings": ":material/calendar_month: Listing meetings",
    "search_meetings": ":material/search: Searching",
    "read_meeting": ":material/description: Reading",
    "submit_report": ":material/fact_check: Checking citations",
    "context_compaction": ":material/compress: Trimming old results to fit context",
}


_FLAG_ICONS = {
    "slipped_date": ":material/event_busy:",
    "reversed_decision": ":material/swap_horiz:",
    "unowned_work": ":material/person_off:",
    "repeat_promise": ":material/repeat:",
}
_FLAG_COLORS = {"slipped_date": "orange", "reversed_decision": "red",
                "unowned_work": "violet", "repeat_promise": "blue"}


def _step_text(kind: str, name: str, args: object) -> str | None:
    """One progress line for a traced step; None for steps not worth showing."""
    if kind not in ("tool", "submit"):
        return None
    label = _STEP_LABELS.get(name, name)
    if isinstance(args, dict):
        if name == "search_meetings":
            return f"{label} for \"{args.get('query', '')}\""
        if name == "read_meeting":
            return f"{label} {args.get('meeting_id', '')} from line {args.get('start', 1)}"
    return label


def _run_research(question: str) -> None:
    with st.status("Researching...", expanded=True) as status:
        def on_step(kind: str, name: str, args: object) -> None:
            text = _step_text(kind, name, args)
            if text:
                st.write(text)

        try:
            result = di.build_research(on_step=on_step).execute(
                di.research_request(question))
        except Exception as e:  # never raise into the page
            status.update(label="Research failed", state="error")
            st.session_state["research"] = {"question": question, "error": str(e)}
            return
        if result.report is None:
            status.update(label="Research failed", state="error")
        else:
            status.update(label=f"Done in {result.steps} steps", state="complete",
                          expanded=False)
    st.session_state["research"] = {"question": question, "result": result}


def _citation(c, n: int, k: int, prefix: str = "cite") -> None:
    meeting, _, day = c.meeting_id.rpartition("/")
    st.markdown(f"> {c.quote}")
    with st.popover(f"{meeting} · {day} · line {c.line}", icon=":material/format_quote:",
                    key=f"{prefix}-{n}-{k}"):
        for line, text in di.meeting_lines(c.meeting_id, c.line - 2, c.line + 2):
            st.markdown(f"**{text}**" if line == c.line else text)


def _run_brief(slug: str, day: date) -> None:
    with st.status("Preparing brief...", expanded=True) as status:
        def on_step(kind: str, name: str, args: object) -> None:
            text = _step_text(kind, name, args)
            if text:
                st.write(text)

        try:
            result = di.build_brief(on_step=on_step).execute(slug, day)
        except Exception as e:  # never raise into the page
            status.update(label="Brief failed", state="error")
            st.session_state["brief"] = {"slug": slug, "day": day, "error": str(e)}
            return
        if result.report is None:
            status.update(label="Brief failed", state="error")
        else:
            status.update(label=f"Done in {result.steps} steps", state="complete",
                          expanded=False)
    st.session_state["brief"] = {"slug": slug, "day": day, "result": result}


def _show_brief(state: dict) -> None:
    if "error" in state:
        st.error(f"Could not prepare the brief: {state['error']}")
        return
    result = state["result"]
    brief = result.report
    if brief is None:
        st.error(f"No brief: {result.error}")
        return
    st.markdown(brief.answer)
    if brief.no_record:
        st.success("Nothing to flag for this standup.", icon=":material/check_circle:")
    for n, flag in enumerate(brief.findings, start=1):
        with st.container(border=True):
            st.badge(FLAG_LABELS.get(flag.kind, flag.kind), icon=_FLAG_ICONS.get(flag.kind),
                     color=_FLAG_COLORS.get(flag.kind, "gray"))
            st.markdown(f"**{n}.** {flag.claim}")
            for k, c in enumerate(flag.citations):
                _citation(c, n, k, prefix="brief")
    if brief.open_questions:
        st.info("\n".join(f"- {q}" for q in brief.open_questions),
                title="Ask at the standup", icon=":material/record_voice_over:")
    summary = result.trace_summary or {}
    latency = summary.get("latency_ms")
    st.caption(f"{summary.get('model_calls', '-')} model calls · "
               f"{summary.get('tool_calls', '-')} tool calls · "
               f"{'-' if latency is None else f'{latency / 1000:.1f}s'} · "
               f"trace: {result.trace_location}")


def _brief_section() -> None:
    try:
        meetings = di.list_archived()
    except Exception as e:  # unreadable archive: show, keep the page usable
        st.error(f"Could not read the meeting archive: {e}")
        return
    if not meetings:
        st.info("No meetings archived yet, so there is nothing to brief on.",
                icon=":material/inventory_2:")
        return
    latest: dict[str, date] = {}
    for m in meetings:
        latest[m.meeting_slug] = max(latest.get(m.meeting_slug, m.meeting_date), m.meeting_date)
    series = sorted(latest, key=lambda s: latest[s], reverse=True)
    st.caption("Before the next standup: dates that slipped, decisions that were reversed, "
               "work nobody owns and promises repeated without being done. Each flag cites "
               "at least two meetings.")
    with st.container(horizontal=True, vertical_alignment="bottom"):
        slug = st.selectbox("Meeting series", series, key="brief_series")
        day = st.date_input("As of", value=date.today(), key="brief_day")
        go = st.button("Prepare brief", icon=":material/summarize:", type="primary",
                       key="brief_go")
    if go and slug:
        _run_brief(slug, day)
    state = st.session_state.get("brief")
    if state:
        _show_brief(state)


def _show_research(state: dict) -> None:
    if "error" in state:
        st.error(f"Could not run research: {state['error']}")
        return
    result = state["result"]
    report = result.report
    if report is None:
        st.error(f"No report: {result.error}")
        return
    with st.container(border=True):
        st.markdown(f"**{state['question']}**")
        st.markdown(report.answer)
    if report.no_record:
        st.info("The archived meetings hold no record of this.", icon=":material/search_off:")
    for n, finding in enumerate(report.findings, start=1):
        with st.container(border=True):
            st.markdown(f"**{n}.** {finding.claim}")
            for k, c in enumerate(finding.citations):
                _citation(c, n, k)
    if report.open_questions:
        st.warning("\n".join(f"- {q}" for q in report.open_questions),
                   title="Open questions", icon=":material/help:")
    summary = result.trace_summary or {}
    with st.container(horizontal=True):
        st.metric("Steps", result.steps)
        st.metric("Tool calls", summary.get("tool_calls", "-"))
        st.metric("Tokens in", summary.get("tokens_in", "-"))
        latency = summary.get("latency_ms")
        st.metric("Model time", "-" if latency is None else f"{latency / 1000:.1f}s")
    st.caption(f"Trace: {result.trace_location}")


def _ask_section() -> None:
    try:
        meetings = di.list_archived()
    except Exception as e:  # unreadable archive: show, keep the page usable
        st.error(f"Could not read the meeting archive: {e}")
        return
    if not meetings:
        st.info("No meetings archived yet. Fetched transcripts are archived automatically, "
                "or import a folder with `python -m standup_copilot archive import "
                "<dir> --slug <name>`.", icon=":material/inventory_2:")
        return
    series = sorted({m.meeting_slug for m in meetings})
    st.caption(f"Researches {len(meetings)} archived meetings across {len(series)} "
               f"series ({meetings[0].meeting_date} to {meetings[-1].meeting_date}). "
               "Every claim is backed by a quote that is checked against the transcript.")
    picked = st.pills("Examples", EXAMPLE_QUESTIONS, key="ask_example")
    with st.form("ask_form", border=False):
        question = st.text_input("Question", value=picked or "", key="ask_question",
                                 placeholder="e.g. Why does the checkout work keep slipping?")
        asked = st.form_submit_button("Research", icon=":material/travel_explore:",
                                      type="primary", key="ask_submit")
    if asked and question.strip():
        _run_research(question.strip())
    state = st.session_state.get("research")
    if state:
        _show_research(state)


# ---------- trust ----------

_AGENT_NAMES = {"projects": "Project sorting", "raw": "Extraction (raw loop)", "langgraph": "Extraction (LangGraph)",
                "agents_sdk": "Extraction (Agents SDK spike)", "research": "Ask",
                "brief": "Pre-standup brief"}
_SUITE_NAMES = {"extraction": "Extraction", "holdout": "Extraction, held-out",
                "research": "Ask (research)"}
GUARDRAILS = (
    ("Quotes are checked", "Every action item and every citation must quote the "
     "transcript word for word. If the quote is not there, the agent's answer is sent "
     "back to fix, not saved."),
    ("Patterns need two meetings", "A brief flag (slipped date, reversed decision...) "
     "must cite at least two different meetings."),
    ("Rules live in code", "Due dates only on actions, dates resolved by a tool, "
     "at most 5 flags: enforced by validators, not by asking the model nicely."),
    ("Transcripts are data", "Text in a meeting is never followed as an instruction. "
     "An eval plants a prompt injection and checks the agent ignores it."),
    ("Bounded runs", "Step budget, repeat-call guard and context trimming stop runaway "
     "loops and cost."),
    ("Your data stays local", "Transcripts and trackers live in data_store/ on this "
     "machine; only the model call leaves it."),
)


def _trust_section() -> None:
    try:
        report = di.trust_report()
    except Exception as e:  # never raise into the page
        st.error(f"Could not build the trust report: {e}")
        return
    st.caption("Why you can believe what StandupCopilot tells you: what is checked in code, "
               "how it scores on tests, and what the checks caught in real runs.")
    guard = report.guard
    latest = {(r.suite, r.engine): r for r in report.latest}
    with st.container(horizontal=True):
        for suite in ("extraction", "holdout", "research"):
            runs = [r for (s, _), r in latest.items() if s == suite]
            if runs:
                best = max(runs, key=lambda r: r.pass_rate)
                st.metric(f"{_SUITE_NAMES[suite]} evals", f"{best.passed}/{best.total}",
                          help=f"latest run, best engine ({best.engine})", border=True)
        st.metric("Bad outputs caught", guard.caught, border=True,
                  help="answers the checks sent back before anything was saved or shown")
        st.metric("Accepted first try", f"{guard.first_try_rate:.0%}", border=True,
                  help=f"of {guard.runs_with_output} runs that produced an answer")

    st.subheader("What is enforced in code", anchor=False)
    cols = st.columns(3)
    for i, (title, text) in enumerate(GUARDRAILS):
        with cols[i % 3].container(border=True, height="stretch"):
            st.markdown(f"**{title}**")
            st.caption(text)

    st.subheader("What the checks caught", anchor=False)
    st.markdown(
        f"Across **{report.total_runs}** traced agent runs, the checks rejected "
        f"**{guard.invented_quotes}** invented quotes and **{guard.rule_violations}** rule "
        f"violations. **{guard.fixed_after_retry}** runs fixed their answer after being "
        f"sent back; **{guard.gave_up}** gave up and saved nothing, so no unchecked output "
        "reached you.")

    if report.history:
        st.subheader("Eval history", anchor=False)
        rows = [{"run": r.started_at, "suite": _SUITE_NAMES.get(r.suite, r.suite),
                 "engine": r.engine, "passed": r.passed, "cases": r.total,
                 "pass rate": r.pass_rate} for r in report.history]
        st.dataframe(rows, hide_index=True, alt="Every saved eval run, oldest first",
                     column_config={"run": st.column_config.DatetimeColumn(
                                        "run", format="MMM D, HH:mm"),
                                    "pass rate": st.column_config.ProgressColumn(
                                        "pass rate", min_value=0.0, max_value=1.0,
                                        format="percent")})
    if report.agents:
        st.subheader("Cost and speed per agent", anchor=False)
        st.dataframe([{"agent": _AGENT_NAMES.get(a.agent, a.agent), "runs": a.runs,
                       "avg time (s)": round(a.mean_latency_ms / 1000, 1),
                       "avg tokens in": round(a.mean_tokens_in),
                       "avg model calls": round(a.mean_model_calls, 1),
                       "avg cost ($)": round(a.mean_cost_usd, 4),
                       "total cost ($)": round(a.total_cost_usd, 2)}
                      for a in report.agents],
                     hide_index=True, alt="Average time, tokens, model calls and cost per agent")
        st.caption("Cost is notional: list price per million tokens (STANDUP_PRICE_IN_PER_MTOK / "
                   "_OUT_PER_MTOK in .env). The SubAPI gateway is a subscription, so the real "
                   "marginal bill is zero; this is what a metered API key would charge.")
    st.caption("Caveat: the eval cases were written alongside the demo meetings, so the "
               "scores are an easy, in-sample test. Held-out and repeated runs are next.")


# ---------- today tab ----------

_STATUS_COLORS = {"on_track": "green", "at_risk": "orange", "off_track": "red"}
_STATUS_ICONS = {"on_track": ":material/check_circle:", "at_risk": ":material/warning:",
                 "off_track": ":material/error:"}
HEALTH_HELP = ("Scores your own open work in the project, across all its meetings: 100 "
               "minus points for your overdue items (6 each, max 30), open blockers (8 each, "
               "max 24), open risks (3 each, max 12), and the share of your open work that is "
               "stuck (up to 25). Decisions don't count; other people's items are shown, not "
               "scored. On track 75+, at risk 50–74, off track below 50.")


def _project_label(view, series: str) -> str:
    name = (view.project_of or {}).get(series)
    return wh.project_title(series) if name is None or name == series else name


def _health_card(h) -> None:
    with st.container(border=True, height="stretch"):
        st.markdown(f"**{wh.project_title(h.project) if h.unsorted else h.project}**")
        with st.container(horizontal=True, vertical_alignment="center"):
            st.badge(STATUS_LABELS[h.status], icon=_STATUS_ICONS[h.status],
                     color=_STATUS_COLORS[h.status])
            if h.unsorted:
                st.badge("Not in a project", color="gray", icon=":material/help:")
            elif h.suggested:
                st.badge("Grouping suggested", color="blue", icon=":material/auto_awesome:")
            if h.early:
                st.badge(f"Early: {h.meetings} meeting{'s' if h.meetings != 1 else ''}",
                         color="gray")
        st.metric("Your health", f"{h.score}/100", help=HEALTH_HELP)
        if h.signals:
            st.markdown("\n".join(f"- {signal_text(s)} :gray[(−{s.penalty})]"
                                   for s in h.signals))
        else:
            st.caption("Nothing of yours overdue, blocked or stuck.")
        last = f"last met {h.last_meeting:%d %b}" if h.last_meeting else "no meetings logged"
        meetings = f"{len(h.series)} meeting series · " if len(h.series) > 1 else ""
        st.caption(f"{h.open_work} yours open · {h.others_open} others' open · "
                   f"{meetings}{last}")


REVIEW_NOTICE = "review_notice"


def _review(meeting: str, item_id: int, accept: bool, summary: str) -> None:
    try:
        di.review_close(meeting, item_id, accept)
    except Exception as e:  # show, never crash the page
        st.session_state[REVIEW_NOTICE] = f"error:Could not save your answer: {e}"
        return
    st.session_state[REVIEW_NOTICE] = (f"Closed: {summary}" if accept
                                       else f"Kept open: {summary}")


def _awaiting_section(view) -> None:
    """The agent may not close items by itself: it proposes, the owner decides."""
    notice = st.session_state.pop(REVIEW_NOTICE, None)
    if notice and notice.startswith("error:"):
        st.error(notice.removeprefix("error:"))
    elif notice:
        st.success(notice)
    if not view.awaiting_ok:
        return
    st.subheader(f"Done? Waiting for your OK ({len(view.awaiting_ok)})", anchor=False,
                 help="The agent heard these were finished. Nothing is closed until you "
                      "confirm; every answer is logged to improve the agent.")
    for e in view.awaiting_ok:
        with st.container(border=True):
            st.markdown(f"**{e.item.summary}** :gray[· {_project_label(view, e.project)} · "
                        f"{e.item.owner}]")
            st.caption(f"{e.item.proposed_on:%d %b}: “{e.item.proposed_close}”")
            with st.container(horizontal=True):
                key = f"{e.project}-{e.item.id}"
                st.button("Yes, close it", key=f"ok-{key}", type="primary",
                          icon=":material/check:", on_click=_review,
                          args=(e.project, e.item.id, True, e.item.summary))
                st.button("No, keep open", key=f"no-{key}", icon=":material/undo:",
                          on_click=_review, args=(e.project, e.item.id, False, e.item.summary))


def _entry_rows(view, entries, when: str) -> list[dict]:
    return [{"when": when, "project": _project_label(view, e.project),
             "item": e.item.summary, "due": e.item.due_date or ""} for e in entries]


def _today_section(my_names: list[str]) -> None:
    if not my_names:
        st.info("Set your name in Settings first: Today shows your own work, and your "
                "health score per project is about the items you own.")
        return
    try:
        view = di.today_view(my_names)
    except Exception as e:  # never raise into the page
        st.error(f"Could not build today's view: {e}")
        return
    if not view.projects and not view.other_meetings:
        st.info("No projects yet. Connect Gmail in Settings, then fetch the latest notes.")
        return
    mine = view.mine
    st.caption(f"{view.today:%A %d %B}: your work across projects, worst first.")
    with st.container(horizontal=True):
        st.metric("Projects", len(view.projects), border=True)
        st.metric("Need attention", view.needs_attention, border=True,
                  help="your work there is at risk or off track")
        st.metric("Your overdue", view.overdue, border=True)
        st.metric("Due today", len(mine.due_today), border=True)
        st.metric("Your open blockers", view.open_blockers, border=True)
    _awaiting_section(view)
    unchecked = [h for h in view.projects if h.unsorted or h.suggested]
    if unchecked:
        st.info("Some meetings aren't confirmed in a project yet, so grouping may be off. "
                "Check them in Settings › Projects.", icon=":material/info:")

    st.subheader("Project health", anchor=False, help=HEALTH_HELP)
    cols = st.columns(3)
    for i, h in enumerate(view.projects):
        with cols[i % 3]:
            _health_card(h)

    st.subheader("Needs you", anchor=False)
    rows = (_entry_rows(view, mine.overdue, "Overdue")
            + _entry_rows(view, mine.due_today, "Today")
            + _entry_rows(view, mine.due_soon, "Next working day"))
    if rows:
        st.dataframe(rows, hide_index=True, alt="Your overdue and due-soon items")
    else:
        st.success("Nothing of yours is overdue or due today.")
    if view.other_meetings:
        st.subheader("Yours from 1:1s and other meetings", anchor=False)
        st.dataframe([{"meeting": wh.project_title(e.project), "item": e.item.summary,
                       "due": e.item.due_date or ""} for e in view.other_meetings],
                     hide_index=True, alt="Your open items from meetings that aren't projects")
    if view.unowned_blockers:
        st.subheader("Blockers nobody owns", anchor=False)
        st.dataframe([{"project": _project_label(view, e.project), "blocker": e.item.summary,
                       "raised": e.item.first_seen} for e in view.unowned_blockers],
                     hide_index=True, alt="Open blockers with no owner")


# ---------- page ----------

def main() -> None:
    st.set_page_config(page_title="Standup Copilot", layout="wide")
    st.title("Standup Copilot")
    try:
        accounts = _load_accounts()
    except Exception as e:  # a broken accounts index must not take the page down
        st.error(f"Could not read connected accounts: {e}")
        accounts = []
    try:
        settings = di.load_settings()
    except Exception as e:  # unreadable .env: show, keep the page usable
        st.error(f"Could not read settings: {e}")
        settings = {}
    names = _my_names(settings, accounts)
    assignments = _load_projects()
    today_tab, main_tab, trust_tab, settings_tab = st.tabs(
        ["Today", "Action items & Ask", "Trust", "Settings"])
    with today_tab:
        _today_section(names)
    with main_tab:
        _fetch_section(di.default_engine(), accounts)
        _items_section(names, assignments)
        st.divider()
        st.subheader("Pre-standup brief", anchor=False)
        _brief_section()
        st.divider()
        st.subheader("Ask your meetings", anchor=False)
        _ask_section()
    with trust_tab:
        _trust_section()
    with settings_tab:
        _accounts_section(accounts)
        _projects_section(assignments)
        _reminders_section(settings, accounts)
        _gateway_section(settings, [a.email for a in accounts])


main()
