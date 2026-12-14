// Package alerts starts triage from monitoring alerts: it polls the CloudWatch alarms of a
// deployment (read-only) and, when an alarm enters ALARM, hands it to the caller, which runs the
// existing triage flow with its approval gate. Each alarm triggers once per entry into ALARM;
// staying in ALARM, recovering to OK or losing data never triggers.
//
// The last state of every alarm is kept in a small state file, so `watch --once` from cron sees
// the transitions between two runs as a long-running watch does.
package alerts

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"time"
)

// Alarm states as CloudWatch reports them.
const (
	StateOK           = "OK"
	StateAlarm        = "ALARM"
	StateInsufficient = "INSUFFICIENT_DATA"
)

// Alarm is one alarm of the deployment.
type Alarm struct {
	Name    string    `json:"name"`
	ARN     string    `json:"arn"`
	State   string    `json:"state"`
	Reason  string    `json:"reason,omitempty"`
	Metric  string    `json:"metric,omitempty"`
	Service string    `json:"service,omitempty"` // the spec service (tag "service", else the ECS ServiceName dimension)
	Since   time.Time `json:"since,omitempty"`   // when the alarm entered its current state

	// The alarm's definition, passed to triage as context (metric alarms only).
	Description       string      `json:"description,omitempty"` // free text: untrusted
	Namespace         string      `json:"namespace,omitempty"`
	Statistic         string      `json:"statistic,omitempty"`  // Average, Sum, Maximum or a percentile (p95)
	Expression        string      `json:"expression,omitempty"` // metric math alarms: the evaluated expression (Metric is its label)
	Dimensions        []Dimension `json:"dimensions,omitempty"`
	Threshold         *float64    `json:"threshold,omitempty"`
	Comparison        string      `json:"comparison,omitempty"` // GreaterThanThreshold, ...
	Period            int         `json:"period,omitempty"`     // seconds
	EvaluationPeriods int         `json:"evaluation_periods,omitempty"`
}

// Dimension is one CloudWatch metric dimension.
type Dimension struct {
	Name  string `json:"name"`
	Value string `json:"value"`
}

// Source lists the deployment's alarms (CloudWatch; tests use a fake).
type Source interface {
	Alarms(ctx context.Context) ([]Alarm, error)
}

// Watcher polls a Source and calls Triage with the alarms that entered ALARM.
type Watcher struct {
	Source Source
	// Triage runs once per poll in which at least one alarm entered ALARM, with those alarms
	// (triage covers the whole deployment, so alarms that fire together share one triage).
	Triage func(ctx context.Context, fired []Alarm) error
	UI     io.Writer
	// Interval between polls (default 60s); Timeout ends the watch (0 = until ctx is done).
	Interval, Timeout time.Duration
	// Once polls a single time (cron, CI, tests).
	Once bool
	// Firing also triggers alarms that are already in ALARM on the first poll without a saved
	// state; by default they only become the baseline (they did not change while watched).
	Firing bool
	// StatePath keeps the last state of every alarm between runs ("" = memory only).
	StatePath string
	// Wait is the test seam for the pause between polls; it returns false when ctx is done.
	Wait func(ctx context.Context, d time.Duration) bool

	states    map[string]string
	baselined bool // states hold a previous observation (earlier poll or saved state)
}

// Run polls until ctx is done, the timeout passes, or after one poll with Once. With Once the
// error of the poll or of the triage is returned (non-zero exit for CI); a long-running watch
// reports errors and keeps polling.
func (w *Watcher) Run(ctx context.Context) error {
	if w.Timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, w.Timeout)
		defer cancel()
	}
	interval := w.Interval
	if interval <= 0 {
		interval = time.Minute
	}
	for {
		fired, err := w.Poll(ctx)
		if err != nil {
			if w.Once {
				return err
			}
			if ctx.Err() != nil {
				return nil
			}
			w.say("  ✗ %v (retrying in %s)", err, interval)
		}
		if len(fired) > 0 && w.Triage != nil {
			if terr := w.Triage(ctx, fired); terr != nil {
				if w.Once {
					return terr
				}
				w.say("  ✗ triage: %v", terr)
			}
		}
		if w.Once {
			return nil
		}
		if !w.wait(ctx, interval) {
			if w.Timeout > 0 && ctx.Err() == context.DeadlineExceeded {
				w.say("  watch ended: --timeout %s reached", w.Timeout)
			}
			return nil
		}
	}
}

// Poll reads the alarms once, records their states and returns those that entered ALARM since
// the previous observation (from OK or INSUFFICIENT_DATA, or a new alarm seen in ALARM).
func (w *Watcher) Poll(ctx context.Context) ([]Alarm, error) {
	alarms, err := w.Source.Alarms(ctx)
	if err != nil {
		return nil, err
	}
	w.load()
	sort.Slice(alarms, func(i, j int) bool { return alarms[i].Name < alarms[j].Name })
	next := map[string]string{}
	var fired []Alarm
	for _, a := range alarms {
		next[a.Name] = a.State
		prev, known := w.states[a.Name]
		switch {
		case a.State == StateAlarm && known && prev != StateAlarm:
			fired = append(fired, a)
		case a.State == StateAlarm && !known && (w.baselined || w.Firing):
			fired = append(fired, a)
		case a.State == StateAlarm && !known:
			w.say("  • %s is already in ALARM%s (baseline: watch triggers on the next change; --firing triages it now)", a.Name, since(a))
		case known && prev == StateAlarm && a.State != StateAlarm:
			w.say("  ✔ %s: %s → %s", a.Name, prev, a.State)
		}
	}
	w.states, w.baselined = next, true
	w.save()
	for _, a := range fired {
		svc := a.Service
		if svc == "" {
			svc = "-"
		}
		w.say("\n  ⚠ ALARM %s (service %s, metric %s)%s\n    %s", a.Name, svc, a.Metric, since(a), a.Reason)
	}
	return fired, nil
}

func since(a Alarm) string {
	if a.Since.IsZero() {
		return ""
	}
	return " since " + a.Since.UTC().Format("15:04:05Z")
}

func (w *Watcher) say(f string, args ...any) {
	if w.UI != nil {
		fmt.Fprintf(w.UI, f+"\n", args...)
	}
}

func (w *Watcher) wait(ctx context.Context, d time.Duration) bool {
	if w.Wait != nil {
		return w.Wait(ctx, d)
	}
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-t.C:
		return true
	}
}

// stateFile is the saved state: alarm name => last state.
type stateFile struct {
	Alarms map[string]string `json:"alarms"`
}

func (w *Watcher) load() {
	if w.states != nil {
		return
	}
	w.states = map[string]string{}
	if w.StatePath == "" {
		return
	}
	b, err := os.ReadFile(w.StatePath) // #nosec G304 -- the state file infra-pilot keeps in the app's runs directory
	if err != nil {
		return
	}
	var s stateFile
	if json.Unmarshal(b, &s) == nil && s.Alarms != nil {
		w.states, w.baselined = s.Alarms, true
	}
}

// save writes the state file; a failure only costs the cross-run memory, never the watch.
func (w *Watcher) save() {
	if w.StatePath == "" {
		return
	}
	b, _ := json.MarshalIndent(stateFile{Alarms: w.states}, "", "  ")
	if os.MkdirAll(filepath.Dir(w.StatePath), 0o700) != nil {
		return
	}
	tmp := w.StatePath + ".tmp"
	if os.WriteFile(tmp, append(b, '\n'), 0o600) == nil {
		_ = os.Rename(tmp, w.StatePath)
	}
}
