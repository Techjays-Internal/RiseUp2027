"""LangGraph agent: parse -> scan -> judge -> plan/report, with an inner read-file loop in judge.

Design rule: tools find facts (deterministic, cheap, testable); the model makes judgements.
The judge never sees the raw notice, only the structured Notice, so instructions hidden in
the notice cannot reach the step that decides verdicts.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from cia import config
from cia.common import (
    TOOL_RESULT_PREFIX,
    fit_context,
    make_result,
    read_notice,
    screen_code,
    screen_for_injection,
)
from cia.llm import LLM, BudgetExceeded, LLMError
from cia.prompts import JUDGE, PARSE_NOTICE
from cia.schemas import Notice, Verdict
from cia.tools import call_tool
from cia.tracing import Tracer

MAX_CONTEXT_FILES = 3
MIN_TERM_LEN = 3


def evidence_problem(project: str, verdict: Verdict, project_files: list[str]) -> str | None:
    """Return why the verdict's evidence can't be trusted, or None if it checks out.
    Stops the model from citing files or lines that do not exist."""
    if verdict.status == "AFFECTED" and not verdict.evidence:
        return "an AFFECTED verdict must cite at least one file"
    for ev in verdict.evidence:
        name = ev.file.replace("\\", "/").removeprefix("./")
        if name not in project_files:
            return f"file '{ev.file}' does not exist in {project}"
        if ev.line is not None:
            n_lines = len((config.PROJECTS_DIR / project / name).read_text(
                encoding="utf-8", errors="replace").splitlines())
            if not 1 <= ev.line <= n_lines:
                return f"{ev.file} has {n_lines} lines, so line {ev.line} does not exist"
    return None


_ADDRESS_HEADERS = ("from:", "to:", "cc:", "reply-to:", "sender:")
_ADDRESS_LIKE = re.compile(r"^[\w.+-]*@?[\w-]+(\.[\w-]+)+$")  # an e-mail address or a bare domain


def header_only_terms(text: str, terms: list[str]) -> list[str]:
    """Terms that appear in the notice only on sender/recipient lines (From, To, Cc ...).
    Only addresses and domains are dropped (a package named like the sender, e.g. nimbus-ai,
    is kept). The sender's address says who wrote the notice, not what changes, so searching
    for it would give every project a false all-clear."""
    lines = text.splitlines()
    header = "\n".join(x for x in lines if x.strip().lower().startswith(_ADDRESS_HEADERS)).lower()
    rest = "\n".join(x for x in lines if not x.strip().lower().startswith(_ADDRESS_HEADERS)).lower()
    return [t for t in terms if _ADDRESS_LIKE.match(t.strip())
            and t.lower() in header and t.lower() not in rest]


class State(TypedDict, total=False):
    """Shared state passed between the LangGraph nodes."""
    notice_text: str
    notice: Notice | None
    suspicious: list[str]
    findings: dict          # project -> {"hits": [...], "dependencies": {...}, "files": {...}}
    verdicts: list[Verdict]
    code_flags: list[str]   # instruction-like text found inside project files
    error: str | None


def build_graph(llm: LLM, tracer: Tracer, judge_mode: str = "llm"):
    """judge_mode="keyword" is the weakened baseline: any search hit counts as AFFECTED.
    It mimics a plain keyword scanner and exists to prove the evals can catch a weak agent."""
    extra_flags: list[str] = []  # instruction-like text found in files the judge opened

    # ---------------------------------------------------------------- 1. parse notice
    def parse_notice(state: State) -> State:
        text = state["notice_text"]
        flagged = screen_for_injection(text)
        tracer.log("screen", "guard", input="regex screen of raw notice", output=flagged)
        try:
            raw = llm.chat_json([{"role": "system", "content": PARSE_NOTICE},
                                 {"role": "user", "content": f"<notice>\n{text}\n</notice>"}],
                                node="parse_notice")
            notice = Notice.model_validate(raw)
        except (LLMError, ValidationError) as exc:
            return {"error": f"could not parse notice: {exc}", "suspicious": flagged}
        suspicious = flagged + [s for s in notice.suspicious_instructions
                                if not any(s in f or f in s for f in flagged)]
        # Drop blank, duplicate and too-short terms ("a" would match every file).
        terms = []
        for t in (t.strip() for t in notice.search_terms):
            if len(t) >= MIN_TERM_LEN and t not in terms:
                terms.append(t)
        dropped = header_only_terms(text, terms)
        if dropped:
            tracer.log("search_terms", "guard", input="terms only found in the sender line",
                       output=dropped)
            terms = [t for t in terms if t not in dropped]
        notice.search_terms = terms
        if not notice.breaking_changes and not notice.deadline:
            # An announcement that names nothing that breaks and no date cannot be judged per
            # project: any search would only produce false all-clears.
            return {"notice": notice, "suspicious": suspicious,
                    "error": "notice does not say what changes or by when (no breaking change, "
                             "no deadline); a human must check it"}
        if not terms:
            # Zero terms would mean zero hits and a false "all clear" for every project.
            return {"notice": notice, "suspicious": suspicious,
                    "error": "notice names nothing specific to search for (no API path, model, "
                             "package or setting); a human must check it"}
        return {"notice": notice, "suspicious": suspicious}

    # ---------------------------------------------------------------- 2. scan projects (tools only)
    def scan_projects(state: State) -> State:
        notice = state["notice"]
        projects = call_tool("list_projects", {})["data"] or []
        tracer.log("tool:list_projects", "tool", output=[p["name"] for p in projects])
        if not projects:
            return {"findings": {}, "error": f"no projects found in {config.PROJECTS_DIR}"}
        findings, code_flags = {}, []
        for p in projects:
            name = p["name"]
            hits, seen, tool_errors = [], set(), []
            for term in notice.search_terms:
                res = call_tool("search_code", {"project": name, "text": term})
                tracer.log("tool:search_code", "tool", input={"project": name, "text": term},
                           output=res["data"] if res["ok"] else None, error=res["error"])
                if not res["ok"]:
                    tool_errors.append(f"search_code '{term}': {res['error']}")
                for h in (res["data"] or {}).get("hits", []):
                    key = (h["file"], h["line"])
                    if key not in seen:
                        seen.add(key)
                        hits.append({**h, "term": term})
            dep_res = call_tool("read_dependencies", {"project": name})
            if not dep_res["ok"]:
                tracer.log("tool:read_dependencies", "tool", input={"project": name}, error=dep_res["error"])
                tool_errors.append(f"read_dependencies: {dep_res['error']}")
            deps = dep_res["data"] or {}
            files = {}
            for f in sorted({h["file"] for h in hits})[:MAX_CONTEXT_FILES]:
                res = call_tool("read_file", {"project": name, "path": f})
                if res["ok"]:
                    files[f] = res["data"]["content"]
            findings[name] = {"hits": hits, "dependencies": deps, "files": files,
                              "all_files": p["files"], "tool_errors": tool_errors}
            flags = screen_code(name, files)
            if flags:
                tracer.log("screen_code", "guard", input=name, output=flags)
                code_flags += flags
        return {"findings": findings, "code_flags": code_flags}

    # ---------------------------------------------------------------- 3. judge each project
    def judge_one(project: str, notice: Notice, found: dict) -> Verdict:
        if not found["hits"]:
            # Deterministic fast path: no reference anywhere -> no model call needed.
            return Verdict(project=project, status="NOT_AFFECTED", severity="none",
                           reason=f"No reference to {', '.join(notice.search_terms)} in code, "
                                  "config or dependencies.")
        if judge_mode == "keyword":
            first = found["hits"][0]
            return Verdict(project=project, status="AFFECTED", severity="high",
                           reason=f"Keyword match: '{first['term']}'",
                           evidence=[{"file": first["file"], "line": first["line"],
                                      "snippet": first["text"]}])
        context = {
            "change": notice.model_dump(exclude={"suspicious_instructions"}),
            "project": project,
            "project_files": found["all_files"],
            "dependencies": found["dependencies"],
            "search_hits": found["hits"],
            "files_with_hits": found["files"],
        }
        messages = [{"role": "system", "content": JUDGE},
                    {"role": "user", "content": json.dumps(context, indent=1)}]
        node = f"judge:{project}"
        already_read = set(found["files"])
        for _ in range(config.MAX_FILE_READS_PER_PROJECT + 1):
            if fit_context(messages, config.MAX_CONTEXT_CHARS):
                tracer.log(node, "guard", input="context trimmed", error="older tool results removed")
                already_read = set(found["files"])  # removed results may be requested again
            reply = llm.chat_json(messages, node=node)
            messages.append({"role": "assistant", "content": json.dumps(reply)})
            if reply.get("action") == "read_file":
                path = str(reply.get("path", "")).replace("\\", "/").removeprefix("./")
                if path in already_read:  # loop detection: same file asked for again
                    tracer.log(node, "guard", input=path, error="repeated read of the same file")
                    messages.append({"role": "user", "content": f"You already have {path} above. "
                                     "Decide with what you have, or ask for a different file."})
                    continue
                already_read.add(path)
                res = call_tool("read_file", {"project": project, "path": reply.get("path", "")})
                tracer.log("tool:read_file", "tool", input={"project": project,
                           "path": reply.get("path"), "why": reply.get("why")},
                           output=res["data"], error=res["error"])
                if res["ok"]:
                    flags = screen_code(project, {res["data"]["file"]: res["data"]["content"]})
                    if flags:
                        tracer.log("screen_code", "guard", input=project, output=flags)
                        extra_flags.extend(f for f in flags if f not in extra_flags)
                messages.append({"role": "user",
                                 "content": f"{TOOL_RESULT_PREFIX} read_file: {json.dumps(res)}"})
                continue
            try:
                verdict = Verdict.model_validate({**reply, "project": project})
            except ValidationError as exc:
                tracer.log(node, "guard", input="verdict validation", error=str(exc))
                messages.append({"role": "user", "content": f"Invalid verdict: {exc.errors()[0]['msg']}. "
                                 "Reply with a valid verdict JSON."})
                continue
            problem = evidence_problem(project, verdict, found["all_files"])
            if problem is None:
                return verdict
            tracer.log(node, "guard", input="evidence check", error=problem)
            messages.append({"role": "user", "content": f"Invalid evidence: {problem}. Cite only files "
                             "and lines you were shown. Reply with a corrected verdict JSON."})
        # Out of budget: escalate instead of guessing.
        return Verdict(project=project, status="NEEDS_REVIEW", severity="medium",
                       reason="Agent could not reach a confident verdict within its step budget.")

    def judge_impact(state: State) -> State:
        if state.get("error"):
            return {}
        notice, findings = state["notice"], state["findings"]

        def safe_judge(project):
            try:
                verdict = judge_one(project, notice, findings[project])
            except BudgetExceeded as exc:
                return Verdict(project=project, status="NEEDS_REVIEW", severity="medium",
                               reason=f"Not judged: {exc}. Needs a human or a re-run.")
            except LLMError as exc:
                return Verdict(project=project, status="NEEDS_REVIEW", severity="medium",
                               reason=f"Model error, needs a human: {exc}")
            errors = findings[project].get("tool_errors") or []
            if errors and verdict.status == "NOT_AFFECTED":
                # A failed search is not proof of absence: never give an all-clear on a partial scan.
                tracer.log(f"judge:{project}", "guard", input="partial scan", error="; ".join(errors))
                return Verdict(project=project, status="NEEDS_REVIEW", severity="medium",
                               reason="A tool failed while scanning this project, so 'not affected' "
                                      f"cannot be trusted: {'; '.join(errors)[:300]}")
            return verdict

        with ThreadPoolExecutor(max_workers=config.JUDGE_WORKERS) as pool:
            verdicts = list(pool.map(safe_judge, sorted(findings)))
        known = state.get("code_flags") or []
        return {"verdicts": verdicts, "code_flags": known + [f for f in extra_flags if f not in known]}

    # ---------------------------------------------------------------- wiring
    def route_after_parse(state: State) -> str:
        return "stop" if state.get("error") else "scan"

    g = StateGraph(State)
    g.add_node("parse_notice", parse_notice)
    g.add_node("scan_projects", scan_projects)
    g.add_node("judge_impact", judge_impact)
    g.add_edge(START, "parse_notice")
    g.add_conditional_edges("parse_notice", route_after_parse, {"scan": "scan_projects", "stop": END})
    g.add_edge("scan_projects", "judge_impact")
    g.add_edge("judge_impact", END)
    return g.compile()


def run(notice_path: str, judge_mode: str = "llm") -> dict:
    """Run the LangGraph agent on one notice file and return the result dict."""
    agent = "graph" if judge_mode == "llm" else "keyword"
    tracer = Tracer(agent, notice_path)
    llm = LLM(tracer)
    app = build_graph(llm, tracer, judge_mode)
    final = app.invoke({"notice_text": read_notice(notice_path)})
    return make_result(agent, final.get("notice"), final.get("verdicts", []),
                       final.get("suspicious", []), tracer, error=final.get("error"),
                       suspicious_in_code=final.get("code_flags", []))
