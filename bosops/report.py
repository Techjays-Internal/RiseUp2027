"""Render one triage result as a human-readable Markdown report (the artefact an on-call reads)."""


def resolve(store, eid):
    if eid == "alert":
        return f"ALERT {store.alert['name']}: {store.alert['summary']}"
    kind, _, rest = eid.partition(":")
    if kind == "log":
        svc, _, n = rest.rpartition(":")
        try:
            return store.logs[svc][int(n) - 1]
        except Exception:
            return "(unresolvable)"
    if kind == "deploy":
        try:
            d = store.deploys[int(rest)]
            return f"{d['ts']} {d['service']} {d['from_version']}->{d['to_version']}: {d['summary']}"
        except Exception:
            return "(unresolvable)"
    if kind == "metric":
        for m in store.metrics:
            if store._mid(m) == eid:
                v = [p[1] for p in m["points"]]
                return f"{eid}: first={v[0]} last={v[-1]} max={max(v)} ({m['unit']})"
    return "(unresolvable)"


def render(store, res, agent_name, proposal=None, truth=None):
    a = store.alert
    out = [f"# Triage report: {store.id}", "",
           f"- **Alert:** `{a['name']}` ({a['severity']}) on `{a['service']}` in `{a['env']}` at {a['fired_at']}",
           f"- **Summary:** {a['summary']}", f"- **Agent:** {agent_name} | status `{res['status']}` | "
           f"{res['tool_calls']} tool calls, {res['llm_calls']} LLM calls, {res['wall_s']}s", ""]
    ans = res.get("answer")
    if not ans:
        out += ["**No valid answer.** Problems: " + "; ".join(res["problems"]), ""]
        return "\n".join(out)
    out += ["## Hypotheses (best first)", ""]
    for i, h in enumerate(ans["hypotheses"], 1):
        out += [f"### {i}. `{h['root_cause']}` (confidence {h['confidence']:.2f})", "", h["summary"], ""]
        if h["evidence"]:
            out += ["Evidence:"] + [f"- `{e}`: {resolve(store, e)}" for e in h["evidence"]] + [""]
        if h["evidence_invalid"]:
            out += [f"UNGROUNDED (cited but never retrieved, ignored): {h['evidence_invalid']}", ""]
        out += [f"- **Would confirm:** {h['confirm_with']}", f"- **Rules out:** {h['rule_out_if']}", ""]
    out += ["## Proposed fix (NOT executed: needs human approval)", ""]
    fx = ans["proposed_fix"]
    if fx:
        out += [f"`{fx['runbook']}` {fx['params']}", "", f"Rationale: {fx['rationale']}", ""]
    elif ans.get("proposed_fix_rejected"):
        out += [f"Agent proposed a fix that failed validation and was dropped: {ans['proposed_fix_rejected']}", ""]
    else:
        out += ["None (no runbook applies, or evidence is insufficient).", ""]
    if proposal:
        out += ["## Gate", "", f"- proposal `{proposal['id']}`: status **{proposal['status']}**",
                f"- dry run: {proposal['dry_run']['plan'] if proposal.get('dry_run') else 'not run'}",
                f"- next: `python3 -m bosops approve {proposal['id']} --as <your-name>` then `python3 -m bosops execute {proposal['id']}`", ""]
    if truth is not None:
        ok = ans["hypotheses"][0]["root_cause"] == truth["root_cause"]
        out += ["## Answer key (evaluation only)", "", f"Truth: `{truth['root_cause']}`. Top-1 {'CORRECT' if ok else 'WRONG'}.", ""]
    return "\n".join(out)
