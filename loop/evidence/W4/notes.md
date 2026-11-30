# W4: demo command twice under 6 minutes

## What I did
- `npm run demo:time` (`scripts/demo-time.ts`): runs `npm run demo:week1` twice in sequence, teeing its output.
  Each run passes only if it exits 0, takes under 6 minutes, and its run folder (read from hunt's `run: ...` line)
  has a `report.md` with at least one proven bug (a `## ` heading). It writes run number, run id, time, exit code,
  proven count and result to `loop/evidence/W4/times.md`, and exits 1 on any failure.
- A run is killed at the 6-minute mark (process group SIGTERM): it has already failed, and model quota is shared.
- If run 1 fails, run 2 is not started; times.md then shows one row and `Overall: FAIL`.
- If hunt exits 3 (usage limit / sign-in), demo:time exits 3 too, so a model outage is not read as a broken demo.
- README "Run the agent" lists the command.

## How the failure cases are proved
`tests/demo-time.test.ts` (log: `unit-test.log`): slow run (exactly 6m00s fails, 1 ms less passes; killed run fails),
non-zero exit, no run folder in output, no report.md, report with "None.", and times.md saying FAIL unless two runs pass.

## What I did not do
- I did not run `npm run demo:time` myself: START.md says the driver runs that live check. Its run writes `times.md`
  here with the two real run ids. Earlier proved keyboard-kai hunts today took 2-3 minutes each
  (e.g. `2026-12-03T10-34-51-021Z-keyboard-kai`, 10:34:51 to 10:37:52 UTC), so the limit should hold.
- `demo:week1` keeps `HUNT_HEADED=1`, so each run opens its report.md in the default viewer.

## How to see it
`npm run demo:time`, then `cat loop/evidence/W4/times.md` and `cat runs/<run id>/report.md`.
