package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/alerts"
	"infra-pilot/internal/approval"
	"infra-pilot/internal/fsutil"
	"infra-pilot/internal/guardrails"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/trace"
	"infra-pilot/internal/triage"
)

// watchFlags are the flags of alert-triggered triage (`watch <app>`).
type watchFlags struct {
	interval, timeout time.Duration
	firing            bool
	// retriageAfter (opt-in, 0 = off): re-triage an alarm still in ALARM when its previous triage
	// was declined or escalated and this long has passed since it started.
	retriageAfter time.Duration
}

// Test seams: the triage started for an alarm (the full `triage` flow with its approval gate)
// and the AWS CLI runner of the alarm source (nil = execx.Run).
var (
	operatorCIDRs                = (*pipeline.P).OperatorCIDRs
	triageForAlarm               = runTriage
	alarmRunner    alerts.Runner = nil
	watchNow                     = time.Now
)

func watchCmd(o *opts) *cobra.Command {
	var f watchFlags
	cmd := &cobra.Command{
		Use:   "watch [app]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Watch an app's CloudWatch alarms and start triage when one fires; without an app, apply approved infra-pilot PRs",
		Long: `watch <app> polls the deployment's CloudWatch alarms (read-only: describe-alarms and
list-tags-for-resource) every --interval. When an alarm enters ALARM it prints the alarm and
starts the same flow as ` + "`infra-pilot triage <app> --alarm <name>`" + `: the alarm (metric, threshold,
dimensions, state reason) and the changes before it as evidence, read-only investigation, AI root
cause, ONE runbook or an escalation, the same approval (type yes; delegated approval or the dev auto-approval of
safe runbooks work as for triage), re-verify. Alarms that fire in the same poll share one triage.
An alarm triggers once per entry into ALARM; staying in ALARM or recovering never triggers.

Alarms come from the cloudwatch-alarms module: names start with "<app>-" and carry the tags
app=<app> and service=<service>. Each alarm is recorded in the trace of
.infra-pilot/runs/<app>/watch-<timestamp>/ (infra-pilot trace <app> --run watch-…); the last
state of every alarm is kept in .infra-pilot/runs/<app>/alarm-state.json, so --once from cron
sees the transitions between two runs. Alarms already in ALARM when watching starts are the
baseline; --firing triages them at once (CI: watch <app> --once --firing).

When an alarm that started a triage returns to OK, watch appends a timestamped "cleared" event
to that watch's record (watch-<timestamp>/watch.jsonl, next to its trace), so alarm-back-to-OK is
confirmed by infra-pilot itself; the alarms awaiting it are kept in
.infra-pilot/runs/<app>/alarm-triaged.json across --once runs. --retriage-after <duration>
(default off) triages an alarm again when it is still in ALARM, its previous triage was declined
or escalated, and the duration has passed since that triage started; the guardrails (cooldown,
hourly limit, hard stop) apply to it as to any triage.

watch without an app applies infra-pilot pull requests as soon as they are approved
(approval.mode: pr; --once checks once).`,
		RunE: func(cmd *cobra.Command, args []string) error {
			if len(args) == 0 && o.app == "" {
				if o.env != "" {
					return errors.New("watch --env needs an app: infra-pilot watch <app> --env " + o.env)
				}
				return runWatchPRs(cmd, o)
			}
			o.useArg(args)
			return runWatchAlarms(cmd, o, f)
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().BoolVar(&o.once, "once", false, "check once and exit (for cron or CI)")
	cmd.Flags().DurationVar(&f.interval, "interval", time.Minute, "alarm watch: time between two checks of the alarms")
	cmd.Flags().DurationVar(&f.timeout, "timeout", 0, "alarm watch: stop watching after this long (0 = until Ctrl+C)")
	cmd.Flags().BoolVar(&f.firing, "firing", false, "alarm watch: also triage alarms that are already in ALARM when watching starts")
	cmd.Flags().DurationVar(&f.retriageAfter, "retriage-after", 0, "alarm watch: re-triage an alarm still in ALARM this long after a declined or escalated triage (0 = off)")
	return cmd
}

// runWatchAlarms is `watch <app>`: poll the alarms, triage when one enters ALARM.
func runWatchAlarms(cmd *cobra.Command, o *opts, f watchFlags) error {
	if f.interval < time.Second {
		return fmt.Errorf("--interval must be at least 1s (got %s)", f.interval)
	}
	if f.retriageAfter < 0 {
		return fmt.Errorf("--retriage-after must not be negative (got %s; 0 = off)", f.retriageAfter)
	}
	p, c, err := o.pipeline(cmd)
	if err != nil {
		return err
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return err
	}
	if s.Target.Cloud != "aws" {
		return fmt.Errorf("alarm watch reads CloudWatch alarms: %s is a %s deployment (use infra-pilot triage %s)", p.App, s.Target.Cloud, p.App)
	}
	region := s.Target.Region
	if region == "" {
		region = c.Targets.AWS.Region
	}
	ui := cmd.OutOrStdout()
	var dir, id string // the watch's trace directory, created at the first alarm
	src := &seenSource{src: alarmSource(p.App, region, p.ExecEnv())}
	mem := &watchMemory{path: filepath.Join(p.RunsDir(), watchMemoryFile), runsDir: p.RunsDir(), ui: ui}
	w := &alerts.Watcher{
		Source:    src,
		UI:        ui,
		Interval:  f.interval,
		Timeout:   f.timeout,
		Once:      o.once,
		Firing:    f.firing,
		StatePath: filepath.Join(p.RunsDir(), "alarm-state.json"),
		Triage: func(ctx context.Context, fired []alerts.Alarm) error {
			if dir == "" {
				// Owner-only, and never shared with another watch started in the same second.
				wid, err := fsutil.MkdirUnique(p.RunsDir(), "watch-"+time.Now().UTC().Format("20060102T150405Z"), 0o700)
				if err != nil {
					return err
				}
				id, dir = wid, filepath.Join(p.RunsDir(), wid)
			}
			tr := trace.From(ctx)
			tr.Open(dir, id, "watch") // a previous triage's trace is closed; this one continues
			for _, a := range fired {
				tr.Alert(a.Name, a.State, a.Service, a.Reason)
			}
			fmt.Fprintf(ui, "\n  → starting triage of %s (%d alarm(s); trace %s)\n", p.App, len(fired), id)
			at := watchNow().UTC()
			terr := triageForAlarm(cmd, o, fired)
			mem.triaged(id, fired, at, triageOutcome(terr))
			return terr
		},
	}
	what := fmt.Sprintf("every %s", f.interval)
	if o.once {
		what = "once"
	}
	fmt.Fprintf(ui, "\n  Watching the CloudWatch alarms of %s (%s · %s, %s)\n", p.App, s.Environment, region, what)
	if cidrs, src, err := operatorCIDRs(p, cmd.Context()); err == nil {
		operatorPreflight(cmd.Context(), ui, cidrs, src) // every triage it starts checks again
	}
	return watchLoop(cmd.Context(), w, src, mem, f, o.once, ui)
}

// watchLoop is alerts.Watcher.Run plus two steps after every successful poll: record the alarms
// that started a triage and are back to OK ("cleared"), and add the alarms due for a re-triage
// (--retriage-after) to those that fired.
func watchLoop(ctx context.Context, w *alerts.Watcher, src *seenSource, mem *watchMemory, f watchFlags, once bool, ui io.Writer) error {
	if f.timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, f.timeout)
		defer cancel()
	}
	interval := f.interval
	if interval <= 0 {
		interval = time.Minute
	}
	for {
		fired, err := w.Poll(ctx)
		if err != nil {
			if once {
				return err
			}
			if ctx.Err() != nil {
				return nil
			}
			fmt.Fprintf(ui, "  ✗ %v (retrying in %s)\n", err, interval)
		} else {
			now := watchNow().UTC()
			mem.cleared(src.last, now)
			fired = append(fired, mem.due(src.last, fired, f.retriageAfter, now)...)
		}
		if len(fired) > 0 && w.Triage != nil {
			if terr := w.Triage(ctx, fired); terr != nil {
				if once {
					return terr
				}
				fmt.Fprintf(ui, "  ✗ triage: %v\n", terr)
			}
		}
		if once {
			return nil
		}
		t := time.NewTimer(interval)
		select {
		case <-ctx.Done():
			t.Stop()
			if f.timeout > 0 && ctx.Err() == context.DeadlineExceeded {
				fmt.Fprintf(ui, "  watch ended: --timeout %s reached\n", f.timeout)
			}
			return nil
		case <-t.C:
		}
	}
}

// seenSource remembers the alarms of the last poll (the watcher only returns those that fired).
type seenSource struct {
	src  alerts.Source
	last []alerts.Alarm
}

func (s *seenSource) Alarms(ctx context.Context) ([]alerts.Alarm, error) {
	as, err := s.src.Alarms(ctx)
	if err == nil {
		s.last = as
	}
	return as, err
}

// Triage outcomes kept per alarm; only declined and escalated may be re-triaged.
const (
	outcomeDone      = "done"
	outcomeDeclined  = "declined"
	outcomeEscalated = "escalated"
	outcomeFailed    = "failed"
)

// triageOutcome classifies the error of a triage started by watch.
func triageOutcome(err error) string {
	var v *guardrails.Violation
	switch {
	case err == nil:
		return outcomeDone
	case errors.Is(err, approval.ErrDeclined), errors.Is(err, approval.ErrNoTTY), strings.Contains(err.Error(), "not approved"):
		return outcomeDeclined
	case errors.Is(err, triage.ErrEscalated), errors.As(err, &v):
		return outcomeEscalated
	}
	return outcomeFailed
}

const (
	// watchMemoryFile (in .infra-pilot/runs/<app>) lists the alarms that started a triage and
	// have not cleared yet, across watch runs.
	watchMemoryFile = "alarm-triaged.json"
	// watchRecordFile (in each watch-<timestamp> directory) is the watch's own record: one JSON
	// event per line (triage, retriage, cleared), appended.
	watchRecordFile = "watch.jsonl"
)

// watchEvent is one line of watch.jsonl.
type watchEvent struct {
	Time    time.Time `json:"time"`
	Event   string    `json:"event"` // triage | retriage | cleared
	Alarms  []string  `json:"alarms"`
	State   string    `json:"state,omitempty"`
	Outcome string    `json:"outcome,omitempty"`
	Detail  string    `json:"detail,omitempty"`
}

// triagedAlarm is an alarm that started a triage and has not returned to OK yet.
type triagedAlarm struct {
	Watch   string    `json:"watch"` // watch-<timestamp> directory that triaged it
	At      time.Time `json:"at"`    // when the latest triage started
	Outcome string    `json:"outcome"`
}

// watchMemory is watch-triaged.json plus the record writer. Failures to write it are reported
// and never stop the watch (as the alarm state file).
type watchMemory struct {
	path, runsDir string
	ui            io.Writer
}

func (m *watchMemory) load() map[string]triagedAlarm {
	out := map[string]triagedAlarm{}
	b, err := os.ReadFile(m.path) // #nosec G304 -- infra-pilot's own file in the app's runs directory
	if err == nil {
		_ = json.Unmarshal(b, &out)
	}
	return out
}

func (m *watchMemory) save(as map[string]triagedAlarm) {
	b, _ := json.MarshalIndent(as, "", "  ")
	if err := fsutil.WriteAtomic(m.path, append(b, '\n'), 0o600); err != nil {
		fmt.Fprintf(m.ui, "  ! cannot save %s: %v\n", m.path, err)
	}
}

func (m *watchMemory) record(watch string, e watchEvent) {
	if watch == "" {
		return
	}
	b, _ := json.Marshal(e)
	file := filepath.Join(m.runsDir, watch, watchRecordFile)
	f, err := os.OpenFile(file, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o600) // #nosec G304 -- watch run directory created by infra-pilot
	if err == nil {
		_, err = f.Write(append(b, '\n'))
		if cerr := f.Close(); err == nil {
			err = cerr
		}
	}
	if err != nil {
		fmt.Fprintf(m.ui, "  ! cannot record %s in %s: %v\n", e.Event, file, err)
	}
}

// triaged records a triage started by watch for these alarms and how it ended.
func (m *watchMemory) triaged(watch string, fired []alerts.Alarm, at time.Time, outcome string) {
	as := m.load()
	var names []string
	for _, a := range fired {
		names = append(names, a.Name)
		as[a.Name] = triagedAlarm{Watch: watch, At: at, Outcome: outcome}
	}
	m.save(as)
	m.record(watch, watchEvent{Time: at, Event: "triage", Alarms: names, State: alerts.StateAlarm, Outcome: outcome})
}

// cleared records every triaged alarm that is now OK in the record of the watch that triaged it.
func (m *watchMemory) cleared(alarms []alerts.Alarm, now time.Time) {
	as := m.load()
	changed := false
	for _, a := range alarms {
		t, ok := as[a.Name]
		if !ok || a.State != alerts.StateOK {
			continue
		}
		detail := fmt.Sprintf("back to OK after the triage started %s (outcome %s)", t.At.Format(time.RFC3339), t.Outcome)
		if !a.Since.IsZero() {
			detail += "; CloudWatch state change at " + a.Since.UTC().Format(time.RFC3339)
		}
		m.record(t.Watch, watchEvent{Time: now, Event: "cleared", Alarms: []string{a.Name}, State: a.State, Outcome: t.Outcome, Detail: detail})
		fmt.Fprintf(m.ui, "  ✔ cleared: %s is OK (%s); recorded in %s\n", a.Name, detail, filepath.Join(t.Watch, watchRecordFile))
		delete(as, a.Name)
		changed = true
	}
	if changed {
		m.save(as)
	}
}

// due returns the alarms to re-triage: still in ALARM, not fired in this poll, previous triage
// declined or escalated, started at least after ago. after = 0 is off.
func (m *watchMemory) due(alarms, fired []alerts.Alarm, after time.Duration, now time.Time) []alerts.Alarm {
	if after <= 0 {
		return nil
	}
	as := m.load()
	firedNow := map[string]bool{}
	for _, a := range fired {
		firedNow[a.Name] = true
	}
	var out []alerts.Alarm
	for _, a := range alarms {
		t, ok := as[a.Name]
		if !ok || a.State != alerts.StateAlarm || firedNow[a.Name] || (t.Outcome != outcomeDeclined && t.Outcome != outcomeEscalated) || now.Sub(t.At) < after {
			continue
		}
		detail := fmt.Sprintf("previous triage %s at %s (%s ago, --retriage-after %s)", t.Outcome, t.At.Format(time.RFC3339), now.Sub(t.At).Round(time.Second), after)
		fmt.Fprintf(m.ui, "\n  ↻ re-triage: %s still in ALARM; %s\n", a.Name, detail)
		m.record(t.Watch, watchEvent{Time: now, Event: "retriage", Alarms: []string{a.Name}, State: a.State, Outcome: t.Outcome, Detail: detail})
		out = append(out, a)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out
}

// readWatchRecord reads watch.jsonl.
func readWatchRecord(path string) ([]watchEvent, error) {
	f, err := os.Open(path) // #nosec G304 -- watch record in a run directory
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []watchEvent
	sc := bufio.NewScanner(f)
	for sc.Scan() {
		var e watchEvent
		if err := json.Unmarshal(sc.Bytes(), &e); err != nil {
			return nil, fmt.Errorf("%s: %w", path, err)
		}
		out = append(out, e)
	}
	return out, sc.Err()
}
