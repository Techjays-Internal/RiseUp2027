package alerts

import (
	"bytes"
	"context"
	"errors"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// script returns one alarm list per poll (the last one repeats).
type script struct {
	polls [][]Alarm
	errs  []error
	n     int
}

func (s *script) Alarms(context.Context) ([]Alarm, error) {
	i := min(s.n, len(s.polls)-1)
	s.n++
	if i < len(s.errs) && s.errs[i] != nil {
		return nil, s.errs[i]
	}
	return s.polls[i], nil
}

func states(kv ...string) []Alarm {
	var out []Alarm
	for i := 0; i+1 < len(kv); i += 2 {
		out = append(out, Alarm{Name: kv[i], State: kv[i+1], Service: "web"})
	}
	return out
}

// recorder counts the triage calls per alarm.
type recorder struct {
	calls   int
	byAlarm map[string]int
	err     error
}

func (r *recorder) triage(_ context.Context, fired []Alarm) error {
	r.calls++
	if r.byAlarm == nil {
		r.byAlarm = map[string]int{}
	}
	for _, a := range fired {
		r.byAlarm[a.Name]++
	}
	return r.err
}

func TestTransitionsTriggerOncePerEntryIntoAlarm(t *testing.T) {
	cases := []struct {
		name   string
		polls  [][]Alarm
		firing bool
		want   map[string]int
		calls  int
	}{
		{name: "OK to ALARM triggers once while it stays in ALARM",
			polls: [][]Alarm{states("a", "OK"), states("a", "ALARM"), states("a", "ALARM"), states("a", "ALARM")},
			want:  map[string]int{"a": 1}, calls: 1},
		{name: "each new entry into ALARM triggers again",
			polls: [][]Alarm{states("a", "OK"), states("a", "ALARM"), states("a", "OK"), states("a", "ALARM")},
			want:  map[string]int{"a": 2}, calls: 2},
		{name: "recovery and missing data never trigger",
			polls: [][]Alarm{states("a", "ALARM"), states("a", "OK"), states("a", "INSUFFICIENT_DATA"), states("a", "OK")},
			want:  map[string]int{}, calls: 0},
		{name: "already in ALARM at start is the baseline",
			polls: [][]Alarm{states("a", "ALARM"), states("a", "ALARM")},
			want:  map[string]int{}, calls: 0},
		{name: "--firing triages alarms already in ALARM at start, once",
			polls:  [][]Alarm{states("a", "ALARM", "b", "OK"), states("a", "ALARM", "b", "OK")},
			firing: true, want: map[string]int{"a": 1}, calls: 1},
		{name: "a new deployment's alarm leaves INSUFFICIENT_DATA for ALARM",
			polls: [][]Alarm{states("a", "INSUFFICIENT_DATA"), states("a", "ALARM")},
			want:  map[string]int{"a": 1}, calls: 1},
		{name: "an alarm created while watching that is already in ALARM triggers",
			polls: [][]Alarm{states("a", "OK"), states("a", "OK", "b", "ALARM")},
			want:  map[string]int{"b": 1}, calls: 1},
		{name: "alarms that fire together share one triage, each counted once",
			polls: [][]Alarm{states("a", "OK", "b", "OK"), states("a", "ALARM", "b", "ALARM"), states("a", "ALARM", "b", "ALARM")},
			want:  map[string]int{"a": 1, "b": 1}, calls: 1},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			r := &recorder{}
			w := &Watcher{Source: &script{polls: c.polls}, Firing: c.firing}
			for range c.polls {
				fired, err := w.Poll(context.Background())
				if err != nil {
					t.Fatal(err)
				}
				if len(fired) > 0 {
					_ = r.triage(context.Background(), fired)
				}
			}
			if r.calls != c.calls || len(r.byAlarm) != len(c.want) {
				t.Fatalf("calls %d %v, want %d %v", r.calls, r.byAlarm, c.calls, c.want)
			}
			for k, v := range c.want {
				if r.byAlarm[k] != v {
					t.Fatalf("alarm %s triaged %d times, want %d (%v)", k, r.byAlarm[k], v, r.byAlarm)
				}
			}
		})
	}
}

func TestRunPollsUntilTimeoutAndKeepsGoingAfterErrors(t *testing.T) {
	src := &script{
		polls: [][]Alarm{states("a", "OK"), nil, states("a", "ALARM"), states("a", "ALARM")},
		errs:  []error{nil, errors.New("ThrottlingException"), nil, nil},
	}
	r := &recorder{err: errors.New("runbook not approved")}
	var ui bytes.Buffer
	waits := 0
	w := &Watcher{Source: src, Triage: r.triage, UI: &ui, Interval: 30 * time.Second,
		Wait: func(_ context.Context, d time.Duration) bool {
			if d != 30*time.Second {
				t.Errorf("interval %s", d)
			}
			waits++
			return waits < 4
		}}
	if err := w.Run(context.Background()); err != nil {
		t.Fatal(err)
	}
	if src.n != 4 || r.calls != 1 || r.byAlarm["a"] != 1 {
		t.Fatalf("polls %d, triage %d %v", src.n, r.calls, r.byAlarm)
	}
	out := ui.String()
	for _, want := range []string{"ThrottlingException (retrying in 30s)", "⚠ ALARM a (service web", "✗ triage: runbook not approved"} {
		if !strings.Contains(out, want) {
			t.Errorf("want %q in:\n%s", want, out)
		}
	}
}

func TestOnceReturnsErrorsAndTimeoutEndsTheWatch(t *testing.T) {
	w := &Watcher{Source: &script{polls: [][]Alarm{nil}, errs: []error{errors.New("no credentials")}}, Once: true}
	if err := w.Run(context.Background()); err == nil || !strings.Contains(err.Error(), "no credentials") {
		t.Fatalf("--once must return the poll error: %v", err)
	}
	r := &recorder{err: errors.New("not healed")}
	w = &Watcher{Source: &script{polls: [][]Alarm{states("a", "ALARM")}}, Triage: r.triage, Once: true, Firing: true}
	if err := w.Run(context.Background()); err == nil || r.calls != 1 {
		t.Fatalf("--once --firing must triage and return its error: %v (%d)", err, r.calls)
	}
	var ui bytes.Buffer
	w = &Watcher{Source: &script{polls: [][]Alarm{states("a", "OK")}}, UI: &ui, Interval: time.Millisecond, Timeout: 30 * time.Millisecond}
	start := time.Now()
	if err := w.Run(context.Background()); err != nil || time.Since(start) > 5*time.Second {
		t.Fatalf("timeout: %v after %s", err, time.Since(start))
	}
	if !strings.Contains(ui.String(), "--timeout 30ms reached") {
		t.Fatalf("timeout message missing:\n%s", ui.String())
	}
}

// The saved state lets `watch --once` from cron see a transition between two runs.
func TestStateFileCarriesTransitionsAcrossRuns(t *testing.T) {
	path := filepath.Join(t.TempDir(), "runs", "shop", "alarm-state.json")
	run := func(s ...string) int {
		r := &recorder{}
		w := &Watcher{Source: &script{polls: [][]Alarm{states(s...)}}, Triage: r.triage, Once: true, StatePath: path}
		if err := w.Run(context.Background()); err != nil {
			t.Fatal(err)
		}
		return r.calls
	}
	if run("a", "OK") != 0 || run("a", "ALARM") != 1 || run("a", "ALARM") != 0 || run("a", "OK") != 0 || run("a", "ALARM") != 1 {
		t.Fatal("cron runs must trigger exactly on OK → ALARM")
	}
}
