# infra-pilot ui

`infra-pilot ui` opens a full-screen terminal UI over the same deploy and destroy flows as the CLI.
The pipeline runs in-process; progress arrives through `pipeline.P.Events` and approval is asked
through `pipeline.P.ApproveFunc`. Both hooks are nil for line output (`--plain`).

```
infra-pilot ui          # local emulators (infra-pilot.yaml)
infra-pilot ui --aws    # start in real-AWS mode (infra-pilot.aws.yaml)
```

## Default for deploy, apply and destroy

On an interactive terminal (stdin and stdout), `infra-pilot deploy`, `apply` and `destroy` open
this UI for that one run: straight into the run view, then the approval screen and the result
(with the result box). Enter or `q` on the result exits; the result box and the path of
`last.log` are printed again in the normal terminal so they stay in the scrollback, and the exit
code is the run's (1 on failure, rejection or a stopped run). The command's flags (`--env`, `--target`, `--redraft`, `--run`, …)
apply as on the command line.

Line output is used instead when:

- `--plain` is given, or `INFRA_PILOT_PLAIN=1`;
- `--verbose` is given (every stage and the full tool output, unchanged);
- stdin or stdout is not a terminal (pipes, CI), or `TERM=dumb`;
- approval is delegated (`INFRA_PILOT_DELEGATED_APPROVAL` set), or `approval.mode` is `pr`.

Line output on a terminal: one live line per phase (spinner, current step, elapsed; apply shows
resources done/planned), finalised as `✓`/`✗` with the phase time and its key fact. Phases:
Prepare (target, spec, build, generate), Validate (init, static, plan), Safety (gates, review,
remediate), Deploy (apply; Destroy for a destroy run), Verify (verify, self-healing). Without a
terminal only the final line of each phase is written (no carriage returns, no colour). Colour
is used only on a real terminal and never with `NO_COLOR` or `TERM=dumb`. The approval card ends
with `Approve and deploy to <cloud>? [yes / no] ›` (destroy: `DESTROY <app> on <cloud>? …`);
only a typed `yes` approves. A result box closes every deploy, apply and destroy: live URLs,
checks passed, total time, cost per day when infracost has an estimate, and the destroy command;
on failure what failed, the diagnosis and log links, and the next command.

`infra-pilot show <app> --open` (and `o` in the UI) opens the HTML review in the default web
browser: on macOS the LaunchServices handler of https links (`open -b <bundle id>`), else
`open`; `xdg-open` elsewhere.

## Screens and keys

| Screen | Shows | Keys |
|---|---|---|
| Home | `deployments/*`: target, last run outcome and age, endpoint. Badge: `LOCAL EMULATORS` or `REAL AWS` | `↑↓`/`j k` select · `enter`/`d` deploy · `n` deploy a repository path · `x` destroy · `t` triage (runbooks, see `runbooks/README.md`) · `o` open review · `l` view last.log · `a` toggle real AWS · `r` refresh · `q` quit |
| Repository prompt | path or app name, as for `infra-pilot deploy <repo\|app>` | `enter` deploy · `esc` back |
| Run | live stages (spinner, ✓ ✗ – ■, durations), the current self-healing round, the run's output in a scrollable pane | scroll keys and mouse wheel · `l` full-screen log · `q` twice stops the run (like Ctrl+C): during apply Terraform stops safely and the UI stays (`stopping safely — letting Terraform finish in-flight changes…`); then `Q` (or Ctrl+C) force-kills |
| Stop decision | after a stopped apply: `Apply stopped. N of M resources were created.`, the created resources, a warning when a destroy would also remove earlier resources, the resume and remove commands, and `Keep them, or destroy them? [keep / destroy] ›` | `k` keep · `d` then type `destroy` + `enter` destroys (normal destroy flow, approved by this choice, method `tui`) · `esc` leaves the prompt · `l` log · `q` twice stops and keeps |
| Approval | for a triage runbook: the runbook, its concrete steps, expected effect and confidence; otherwise app · env · target (e.g. ECS Fargate), plan counts and destructive changes, checks (blocking / accepted / advisory), AI risk, recommendation and top concerns (wrapped, at most 3 lines each), cost per day, and the files: Terraform code, plan.txt, review.html, last.log; the prompt asks `Approve and deploy to <cloud>? [yes / no] ›` | `a` then type `yes` + `enter` approves · `r` rejects · `l` log · `p` plan · `c` Terraform code · `o` review in the browser · `esc` leaves the prompt |
| Result | the result box (deploy, apply, destroy), health and route checks, the same files; for triage the outcome, endpoints, diagnosis and log paths | `enter` home (exit in a single run) · `l` log · `p` plan · `c` code · `o` review · `g` diagnosis · `q` quit |
| Viewer | run log (live), last.log, plan or Terraform code, with the file's `file://` link | scroll keys and mouse wheel · `←→` sideways · `/` search, `n`/`N` next/previous · `tab` run log ↔ last.log · `q`/`esc` back |

A footer line on every screen lists its keys.

## Scrolling, log and files

- Scroll keys (run log pane and viewer): `↑↓` (`k j`), `PgUp PgDn` (`b`, `f`/space),
  `Ctrl+U Ctrl+D`, `Home End` (`g G`), and the mouse wheel. The UI captures the mouse for the
  wheel: hold Option (iTerm2, Terminal.app: fn or Option) or Shift (most Linux terminals) to
  select text.
- The log pane follows the newest line. Scrolling up pauses it and the rule above the pane shows
  `paused · ↓ N new line(s) · End to follow`; `End`, or scrolling back to the bottom, resumes.
- The run's output is kept in memory for the whole run (the last 5,000 lines), so `l` shows the
  same history from the run, approval and result screens (live while the run goes on). The
  viewer names `last.log` (Terraform, Docker and tool output in full); `tab` shows it.
- Approval and result list the files of the run with clickable `file://` links (a long path is
  shown relative to the project and linked with an OSC 8 hyperlink):
  `deployments/<app>/terraform/main.tf` (+ `custom.tf`, `providers.tf`, …),
  `.infra-pilot/runs/<app>/<run>/plan.txt`, `review.html` and `last.log`.
- `p` shows plan.txt; when it is not written, the plan is rendered from plan.json exactly as
  `infra-pilot show <app> --section plan` does. `c` shows main.tf, then custom.tf, providers.tf
  and the other generated `.tf` files. `o` opens review.html in the default web browser.
- Viewers never approve: only `a`, typing `yes` and Enter on the approval screen does, and a
  blocked plan still cannot be approved.

## Stopping during apply

The run's context carries an `execx.Stopper`. While `terraform apply` runs, the first stop
request sends SIGINT to Terraform only (it finishes in-flight operations, saves the state and
releases the lock) and the UI stays on the run view; a second, explicit `Q` or Ctrl+C kills
the process group and quits. When Terraform has stopped, the decision screen asks keep or
destroy; nothing is destroyed without the typed `destroy`. Quitting, or a cancelled run, keeps
the resources. See "Stopping a run safely" in the main README for the line-mode prompt, the
non-interactive default (keep) and the stale state lock release rules.

## Approval rules (same as the terminal)

- Only an explicit `a`, then typing `yes`, then `enter` approves. Rejecting, quitting, or a
  cancelled run never approves.
- The record is made by `approval.Ask`: approver = git user name, else the OS user; method `tui`;
  bound to the plan fingerprint, which `ApplyApproved` re-verifies before applying.
- Blocked plans are refused before the approval screen is shown (and the screen refuses too).
- An interactive terminal is required.
- Delegated (`INFRA_PILOT_DELEGATED_APPROVAL`) and self-healing auto-fix approvals work exactly as
  in the CLI; only a fix that needs a human reaches the approval screen.

## Code

- `model.go`: state and key handling (including the graceful stop and the stop decision) · `view.go`: rendering
- `apps.go`: home data (read-only) and the run's files (Terraform, plan, review, log) with the plan/code loaders
- `pager.go`: the scrollable log pane and the full-screen viewer
- `run.go`: `Runner`, `Hooks` and the bridge from the pipeline goroutine to the Bubble Tea loop
- `cmd/infra-pilot/ui.go`: the command, the in-process runner (`deploy` / `apply` / `destroy` /
  triage flows) and `runFullScreen` (the single-run UI of deploy, apply and destroy)
- Line output: `internal/pipeline/output.go` (phases, live line, stage lines, approval card, apply
  progress), `events.go` (result box); `internal/term` (colour, wrapping, padding)
