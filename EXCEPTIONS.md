# Exceptions, Week 3

Where this week departs from the playbook, and why. Numbering continues from Week 2 (E1–E10).

| # | Playbook asks | What happened | Why | Status |
|---|---|---|---|---|
| E11 | Create incident scenarios **on BOS** and record their logs, metrics and deploys | Incidents are synthetic recordings written to match BOS's services and the Week 2 serving stack. Two (INC-07, INC-09) are real Week 2 events | BOS's service images are not in the zip and BOS was never running in our sandbox; the Week 2 GPU host is stopped | open: replace with real recordings when BOS runs in a sandbox |
| E12 | Runbooks the agent can call act on BOS | Runbooks act on a simulated BOS (`runbooks/sim.py`). Each step carries the exact command a live backend would run | No live BOS to act on (E11) | open (HANDOVER.md) |
| E13 | Review your Week 2 feedback and note the top 3 issues | Not done | No Week 2 feedback had reached this repo when the Week 3 work was done | open |
| E14 | Monday-to-Friday build | Built and measured on Friday 18 Dec, the submission day | Week 2's GPU work ran to 12 Dec; Week 3 started late | recorded |
| E15 | (implied) model access for the evaluation | The Gemini key's prepaid credit ran out at about 21:2x IST on 18 Dec (HTTP 402); the participant topped it up and the runs resumed | Week 2's Gemini 3.5 Flash runs used the balance | resolved |
| E16 | (good practice) redact data before it reaches a hosted model | No redaction: incident data is synthetic | Nothing real is sent. Must be added before real BOS logs go to a hosted model (K8sGPT's `--anonymize` is the pattern) | open (HANDOVER.md) |
| E17 | Approval by a human | The approver is a typed name checked against `guardrails/policy.json`, not an authenticated identity | Sandbox-only; there is no SSO in this setup | open: bind approvals to SSO or a signed chat action before real use |
