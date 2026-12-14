"""Agent variants for the before/after table. Each variant changes ONE thing relative to its parent
(the playbook's "change one thing at a time"). A variant is added only after reading why the parent failed;
the numbers and reasoning are in DECISIONS.md ("Variant log").

  v1-bare            tools + taxonomy ids/descriptions + output format                       (parent: none)
  v2-tool-examples   + exact call format per tool                                           (parent: v1)  REGRESSED 14 -> 7, reverted
  v3-checklist       + "check alert, deploys, metrics, logs"                                (parent: v1)  kept
  v4-symptoms        + typical symptoms per root cause                                      (parent: v3)  REGRESSED 17 -> 8, reverted
  v5-loop-guard      + refuse duplicate tool calls; forced-final prompt at budget            (parent: v3)
  v6-repair          + one repair turn on an invalid/ungrounded answer                       (parent: v5)
  v7-timing          + "prefer the cause that explains the timing"                          (parent: v6)
  v8-calibrated      + insufficient_evidence guidance                                       (parent: v7)
"""

BASE = dict(tool_examples=False, checklist=False, symptoms=False, repair=False, loop_guard=False, evidence_first=False, calibration=False)


def _v(**on):
    return dict(BASE, **on)


VARIANTS = {}
VARIANTS["v1-bare"] = _v()
VARIANTS["v2-tool-examples"] = _v(tool_examples=True)
VARIANTS["v3-checklist"] = _v(checklist=True)
VARIANTS["v4-symptoms"] = _v(checklist=True, symptoms=True)
VARIANTS["v5-loop-guard"] = _v(checklist=True, loop_guard=True)
VARIANTS["v6-repair"] = _v(checklist=True, loop_guard=True, repair=True)
VARIANTS["v7-timing"] = _v(checklist=True, loop_guard=True, repair=True, evidence_first=True)
VARIANTS["v8-calibrated"] = _v(checklist=True, loop_guard=True, repair=True, evidence_first=True, calibration=True)

MODELS = {}   # variants pinned to a non-default model (none recorded; a 3B attempt was aborted, see DECISIONS.md)
