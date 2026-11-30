"""LangGraph agent: parse -> scan -> judge -> plan/report, with an inner read-file loop in judge.

Design rule: tools find facts (deterministic, cheap, testable); the model makes judgements.
The judge never sees the raw notice, only the structured Notice, so instructions hidden in
the notice cannot reach the step that decides verdicts.
"""

import json
from concurrent.futures import ThreadPoolExecutor
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import ValidationError

from cia import config
from cia.common import make_result, read_notice, screen_for_injection
from cia.llm import LLM, LLMError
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


class State(TypedDict, total=False):
    """Shared state passed between the LangGraph nodes."""
    notice_text: str
    notice: Notice | None
    suspicious: list[str]
    findings: dict          # project -> {"hits": [...], "dependencies": {...}, "files": {...}}
    verdicts: list[Verdict]
    error: str | None


def build_graph(llm: LLM, tracer: Tracer, judge_mode: str = "llm"):
    """judge_mode="keyword" is the weakened baseline: any search hit counts as AFFECTED.
    It mimics a plain keyword scanner and exists to prove the evals can catch a weak agent."""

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
        notice.search_terms = terms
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
        findings = {}
        for p in projects:
            name = p["name"]
            hits, seen = [], set()
            for term in notice.search_terms:
                res = call_tool("search_code", {"project": name, "text": term})
                tracer.log("tool:search_code", "tool", input={"project": name, "text": term},
                           output=res["data"] if res["ok"] else None, error=res["error"])
                for h in (res["data"] or {}).get("hits", []):
                    key = (h["file"], h["line"])
                    if key not in seen:
                        seen.add(key)
                        hits.append({**h, "term": term})
            deps = call_tool("read_dependencies", {"project": name})["data"] or {}
            files = {}
            for f in sorted({h["file"] for h in hits})[:MAX_CONTEXT_FILES]:
                res = call_tool("read_file", {"project": name, "path": f})
                if res["ok"]:
                    files[f] = res["data"]["content"]
            findings[name] = {"hits": hits, "dependencies": deps, "files": files,
                              "all_files": p["files"]}
        return {"findings": findings}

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
        for _ in range(config.MAX_FILE_READS_PER_PROJECT + 1):
            reply = llm.chat_json(messages, node=node)
            messages.append({"role": "assistant", "content": json.dumps(reply)})
            if reply.get("action") == "read_file":
                res = call_tool("read_file", {"project": project, "path": reply.get("path", "")})
                tracer.log("tool:read_file", "tool", input={"project": project,
                           "path": reply.get("path"), "why": reply.get("why")},
                           output=res["data"], error=res["error"])
                messages.append({"role": "user", "content": f"TOOL_RESULT read_file: {json.dumps(res)}"})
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
                return judge_one(project, notice, findings[project])
            except LLMError as exc:
                return Verdict(project=project, status="NEEDS_REVIEW", severity="medium",
                               reason=f"Model error, needs a human: {exc}")

        with ThreadPoolExecutor(max_workers=config.JUDGE_WORKERS) as pool:
            verdicts = list(pool.map(safe_judge, sorted(findings)))
        return {"verdicts": verdicts}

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
                       final.get("suspicious", []), tracer, error=final.get("error"))
