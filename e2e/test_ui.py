"""End-to-end UI tests with Playwright, against the running app (docker compose up).

    uv run pytest e2e --headed --browser-channel chrome --slowmo 150     # watch it in Chrome
    uv run pytest e2e --browser-channel chrome                           # headless
    E2E_BASE_URL=http://localhost:8010 uv run pytest e2e -k case_005     # one scenario

These call the real model through the app, so the case scenarios cost tokens
(about the same as one eval run), and the last test runs the golden set from the UI.
"""
from __future__ import annotations

import itertools
import json
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

BASE = os.getenv("E2E_BASE_URL", "http://localhost:8010")
CASES_DIR = Path(__file__).resolve().parents[1] / "cases"
ALL_CASES = sorted(p.name for p in CASES_DIR.iterdir() if (p / "expected.json").exists())
# Scenarios run the dev split only: the held-out cases are run once, at the end, by the eval runner.
CASES = json.loads((CASES_DIR.parent / "evals" / "splits.json").read_text())["dev"]
CRITERION_STATES = {"met", "not_met", "not_applicable", "insufficient_evidence"}
N = len(ALL_CASES)  # the worklist shows every case
INSURER_B = [c for c in ALL_CASES if json.loads((CASES_DIR / c / "bundle.json").read_text())["coverage"]["insurer"] == "insurer_b"]
DECISION_FOR = dict(zip(CASES, itertools.cycle(["sign_off", "return_for_info", "decline_to_submit"])))
RUN_TIMEOUT = 150_000


@pytest.fixture(autouse=True)
def _defaults(page: Page):
    page.set_default_timeout(15_000)
    page.set_viewport_size({"width": 1600, "height": 1000})


def expected(case_id: str) -> dict:
    return json.loads((CASES_DIR / case_id / "expected.json").read_text())


# ---------------------------------------------------------------- shell, policy, worklist

def test_app_loads_and_model_is_configured(page: Page):
    page.goto(BASE)
    expect(page.get_by_text("Prior Auth Agent").first).to_be_visible()
    expect(page.get_by_test_id("model-status")).to_contain_text("@")  # "<model> @ <endpoint>"
    for v in ("worklist", "evals", "policy"):
        expect(page.get_by_test_id(f"nav-{v}")).to_be_visible()


def test_policy_page_shows_both_insurers_and_rules(page: Page):
    page.goto(f"{BASE}/#/policy")
    a, b = page.get_by_test_id("policy-insurer_a"), page.get_by_test_id("policy-insurer_b")
    expect(a).to_contain_text("Cedar Health Plan")
    expect(a).to_contain_text("6 wks")
    expect(b).to_contain_text("Lakeside Mutual")
    expect(b).to_contain_text("4 wks")
    expect(page.get_by_text("Status rules in").first).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("ACR Appropriateness"))).to_have_attribute(
        "href", "https://acsearch.acr.org/docs/69483/Narrative")


def test_worklist_search_and_insurer_filter(page: Page):
    page.goto(f"{BASE}/#/worklist")
    items = page.locator("[data-testid^=case-case_]")
    expect(items).to_have_count(N)
    page.get_by_test_id("case-search").fill("case_005")
    expect(items).to_have_count(1)
    expect(page.get_by_test_id("case-case_005")).to_be_visible()
    page.get_by_test_id("case-search").fill("Grace")  # two patients share the first name (case_005, case_029)
    expect(items).to_have_count(2)
    page.get_by_test_id("case-search").fill("")
    page.get_by_test_id("filter-insurer_b").click()
    expect(items).to_have_count(len(INSURER_B))
    page.get_by_test_id("filter-all").click()
    expect(items).to_have_count(N)


def test_page_scrolls_with_mouse_wheel(page: Page):
    for url in (f"{BASE}/#/worklist/case_011", f"{BASE}/#/policy", f"{BASE}/#/evals"):
        page.set_viewport_size({"width": 1470, "height": 800})
        page.goto(url)
        page.wait_for_timeout(800)
        page.mouse.move(800, 500)
        page.mouse.wheel(0, 900)
        page.wait_for_timeout(500)
        assert page.evaluate("window.scrollY") > 0, f"page did not scroll: {url}"
    page.goto(f"{BASE}/#/worklist")
    expect(page.locator("[data-testid^=case-case_]")).to_have_count(N)  # wait for the list before scrolling
    page.mouse.move(150, 600)
    page.mouse.wheel(0, 1500)
    page.wait_for_timeout(500)
    assert page.evaluate("document.querySelector('aside ul').scrollTop") > 0, "worklist sidebar did not scroll"


def test_patient_chart_tab(page: Page):
    page.goto(f"{BASE}/#/worklist/case_005")
    page.get_by_test_id("pane-chart").click()
    expect(page.get_by_test_id("note-text")).to_contain_text("PCP interim note")
    page.get_by_test_id("note-note-005-2").click()
    expect(page.get_by_test_id("note-text")).to_contain_text("PT completed 6 weeks")
    page.get_by_test_id("chart-tab-procedures").click()
    expect(page.get_by_test_id("chart-row")).to_have_count(7)
    page.get_by_test_id("chart-tab-imaging").click()
    expect(page.get_by_text("No records")).to_be_visible()


# ---------------------------------------------------------------- every golden scenario through the UI

@pytest.mark.parametrize("case_id", CASES)
def test_case_scenario(page: Page, case_id: str):
    exp = expected(case_id)
    if exp.get("fault"):
        pytest.skip("harness case: its tool fault is injected by the eval runner, not the app")
    page.goto(f"{BASE}/#/worklist/{case_id}")
    run_btn = page.get_by_test_id("run-agent")
    expect(run_btn).to_be_enabled()
    before = page.url
    run_btn.click()

    # A new run id appears in the URL; follow that run (not an older one for the same case).
    page.wait_for_url(lambda u: u != before and re.search(rf"/{case_id}/{case_id}-\d+$", u) is not None)
    run_id = page.url.rsplit("/", 1)[1]
    card = page.locator(f'[data-testid=run-card][data-run-id="{run_id}"]')
    expect(card).to_be_visible()
    expect(card).to_have_attribute("data-state", re.compile("awaiting_review|error"), timeout=RUN_TIMEOUT)
    expect(card).to_have_attribute("data-state", "awaiting_review")

    # Status matches the golden case, set by the code rules, shown with the golden badge.
    packet = page.get_by_test_id("packet-status")
    expect(packet).to_have_attribute("data-status", exp["expected_status"])
    expect(page.get_by_test_id("golden-match")).to_have_attribute("data-match", "true")

    # Graph strip: always paused at the clinician; no-auth path skips the evidence nodes.
    expect(page.get_by_test_id("node-clinician_review")).to_have_attribute("data-state", "paused")
    expect(page.get_by_test_id("node-set_status")).to_have_attribute("data-state", "done")
    gather = page.get_by_test_id("node-gather_evidence")
    if exp["expected_status"] == "no_auth_required":
        expect(gather).to_have_attribute("data-state", "skipped")
        expect(page.get_by_test_id("no-auth-note")).to_be_visible()
    else:
        expect(gather).to_have_attribute("data-state", "done")
        crit = page.locator("[data-testid^=criterion-C]")
        expect(crit).to_have_count(5)
        for i in range(5):
            assert crit.nth(i).get_attribute("data-status") in CRITERION_STATES

    # Missing documentation and red-flag path.
    for code in exp["must_flag"]:
        expect(page.get_by_test_id(f"missing-{code}")).to_be_visible()
    red = page.get_by_test_id("red-flag")
    expect(red).to_be_visible() if exp["red_flag_path"] else expect(red).to_have_count(0)

    # Trace: expected tools called, forbidden ones not, and the run ends with result + pause.
    tools = {t for t in page.locator('[data-testid=trace-event][data-type=tool_call]').evaluate_all(
        "els => els.map(e => e.dataset.tool)")}
    assert set(exp["must_call"]) <= tools, f"missing tool calls {set(exp['must_call']) - tools}"
    assert not tools & set(exp["must_not_call"]), f"forbidden tool calls {tools & set(exp['must_not_call'])}"
    expect(page.locator('[data-testid=trace-event][data-type=result]')).to_have_count(1)
    expect(page.locator('[data-testid=trace-event][data-type=interrupt]')).to_have_count(1)

    # Cited evidence opens in a modal.
    chips = page.get_by_test_id("evidence-chip")
    if exp["expected_status"] != "no_auth_required":
        expect(chips.first).to_be_visible()
        chips.first.click()
        modal = page.get_by_test_id("modal")
        expect(modal).to_be_visible()
        expect(modal).not_to_contain_text("Loading")
        page.get_by_test_id("modal-close").click()
        expect(modal).to_have_count(0)

    # "Review now" takes the clinician straight to the review panel at the top of the packet.
    page.get_by_test_id("goto-review").click()
    expect(page.get_by_test_id("review-panel")).to_be_in_viewport()
    expect(page.locator('[data-testid=trace-event][data-type=interrupt]')).to_contain_text("Clinician review")

    # Clinician review resumes the paused graph.
    decision = DECISION_FOR[case_id]
    page.get_by_test_id("review-note").fill(f"e2e: {decision}")
    page.get_by_test_id(f"review-{decision}").click()
    expect(page.get_by_test_id("review-recorded")).to_have_attribute("data-decision", decision)
    expect(card).to_have_attribute("data-state", "completed")
    expect(page.get_by_test_id("node-clinician_review")).to_have_attribute("data-state", "done")
    expect(page.locator('[data-testid=trace-event][data-type=clinician_decision]')).to_have_count(1)
    expect(page.get_by_test_id("review-panel")).to_have_count(0)  # no second decision possible
    expect(page.get_by_test_id("review-recorded")).to_contain_text("Next step:")

    # Worklist badge reflects the new run.
    expect(page.get_by_test_id(f"case-{case_id}")).to_contain_text(
        {"ready_to_submit": "Ready to submit", "needs_more_info": "Needs more info",
         "route_to_clinician": "Route to clinician", "no_auth_required": "No auth required"}[exp["expected_status"]])


def test_run_history_switches_runs(page: Page):
    page.goto(f"{BASE}/#/worklist/case_004")
    sel = page.get_by_test_id("run-history")
    expect(sel).to_be_visible()
    options = sel.locator("option")
    assert options.count() >= 1
    latest = options.first.get_attribute("value")
    sel.select_option(latest)
    expect(page.locator(f'[data-testid=run-card][data-run-id="{latest}"]')).to_be_visible()


# ---------------------------------------------------------------- evaluations page (runs the golden set)

def test_evaluations_page_runs_golden_set(page: Page):
    page.goto(f"{BASE}/#/evals")
    btn = page.get_by_test_id("run-evals")
    expect(btn).to_be_enabled()
    btn.click()
    expect(btn).to_contain_text("Running", timeout=10_000)
    expect(btn).to_contain_text("Run dev set", timeout=600_000)  # finished
    rows = page.locator("[data-testid^=eval-row-]")
    n_dev = len(CASES)  # the UI runs the dev split only, never the held-out set
    expect(rows).to_have_count(n_dev)
    expect(page.locator("[data-testid=eval-row-case_037]")).to_have_count(0)
    score = page.get_by_test_id("eval-score").inner_text()
    passed = sum(1 for i in range(n_dev) if rows.nth(i).get_attribute("data-passed") == "true")
    print(f"\nUI dev-set run: {score}")
    assert score.startswith(f"{passed}/{n_dev}")
    # A row opens that run in the worklist.
    page.get_by_test_id("eval-row-case_005").click()
    page.wait_for_url(re.compile(r"#/worklist/case_005/case_005-\d+$"))
    expect(page.get_by_test_id("packet-status")).to_be_visible()
