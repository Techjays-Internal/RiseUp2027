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
    mine_only = second.toggle("My tasks only", key="f_mine", value=bool(my_names),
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


def _items_section(my_names: list[str]) -> None:
    rows = _load_items()
    if not rows:
        st.info("No action items yet. Connect Gmail in Settings, then fetch the latest notes.")
        return
    projects = wh.projects_by_latest(rows)
    project = st.selectbox("Project", projects + [ALL_PROJECTS], key="f_project",
                           format_func=lambda p: p if p == ALL_PROJECTS else wh.project_title(p),
                           help="Latest meeting first; pick another, or all of them")
    one = project != ALL_PROJECTS
    in_view = [r for r in rows if r["meeting"] == project] if one else rows
    st.subheader(wh.project_title(project) if one else ALL_PROJECTS)
    shown = wh.filter_item_rows(in_view, **_filters(in_view, my_names))
    st.caption(f"{len(shown)} of {len(in_view)} items")
    if not shown:
        st.info("No items match these filters.")
        return
    # Only people from this project (all projects: everyone in view).
    _editor(shown, wh.item_owners(in_view), show_meeting=not one)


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
        "type", "owners", "item", "due", "state", "closed", "closed by", "said", "stuck",
        "first seen"]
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
            "stuck": st.column_config.CheckboxColumn(
                "stuck", help="Open, and not mentioned in the last 5+ standups"),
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
    items_tab, settings_tab = st.tabs(["Action items", "Settings"])
    with items_tab:
        _fetch_section(di.default_engine(), accounts)
        _items_section(_my_names(settings, accounts))
    with settings_tab:
        _accounts_section(accounts)
        _reminders_section(settings, accounts)
        _gateway_section(settings, [a.email for a in accounts])


main()
