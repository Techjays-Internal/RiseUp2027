package trace

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"time"
)

// Read loads the events of a trace file in order (unparseable lines are skipped).
func Read(path string) ([]Event, error) {
	f, err := os.Open(path) // #nosec G304 -- trace.jsonl of a run directory
	if err != nil {
		return nil, err
	}
	defer f.Close()
	var out []Event
	sc := bufio.NewScanner(f)
	sc.Buffer(make([]byte, 0, 64*1024), 4*1024*1024)
	for sc.Scan() {
		var e Event
		if json.Unmarshal(sc.Bytes(), &e) == nil {
			out = append(out, e)
		}
	}
	return out, sc.Err()
}

// Latest returns the run directory under runsDir whose trace was written last ("" when none).
func Latest(runsDir string) string {
	ents, _ := os.ReadDir(runsDir)
	var best string
	var bestT time.Time
	for _, e := range ents {
		if !e.IsDir() {
			continue
		}
		st, err := os.Stat(filepath.Join(runsDir, e.Name(), File))
		if err == nil && (best == "" || st.ModTime().After(bestT)) {
			best, bestT = filepath.Join(runsDir, e.Name()), st.ModTime()
		}
	}
	return best
}

// totals sums a trace.
type totals struct {
	ModelCalls, ToolCalls, InputTokens, OutputTokens int
	CostUSD                                          float64
	Wall                                             time.Duration
}

// sum returns the totals of events.
func sum(events []Event) totals {
	var t totals
	for _, e := range events {
		switch e.Type {
		case ModelCall:
			t.ModelCalls++
			t.InputTokens += e.InputTokens
			t.OutputTokens += e.OutputTokens
			t.CostUSD += e.CostUSD
		case ToolCall:
			t.ToolCalls++
		}
	}
	if len(events) > 0 {
		t.Wall = events[len(events)-1].TS.Sub(events[0].TS)
	}
	return t
}

// Timeline writes a readable, ordered timeline of events with totals at the end.
func Timeline(w io.Writer, events []Event) {
	if len(events) == 0 {
		fmt.Fprintln(w, "  (empty trace)")
		return
	}
	start := events[0].TS
	fmt.Fprintf(w, "  %-9s %-10s %-12s %-62s %8s\n", "+TIME", "STAGE", "TYPE", "SUMMARY", "DURATION")
	for _, e := range events {
		dur := ""
		if e.DurationMS > 0 && e.Type != RunEnd {
			dur = fmtDur(time.Duration(e.DurationMS) * time.Millisecond)
		}
		fmt.Fprintf(w, "  %-9s %-10s %-12s %-62s %8s\n", "+"+fmtDur(e.TS.Sub(start)), clip(e.Stage, 10), e.Type, clip(line(e), 62), dur)
	}
	t := sum(events)
	fmt.Fprintf(w, "\n  Model calls %d · tool calls %d · tokens %d in / %d out · AI cost $%.4f · wall time %s\n",
		t.ModelCalls, t.ToolCalls, t.InputTokens, t.OutputTokens, t.CostUSD, fmtDur(t.Wall))
}

// line is the one-line summary of an event.
func line(e Event) string {
	failed := e.OK != nil && !*e.OK
	switch e.Type {
	case RunStart:
		return fmt.Sprintf("%s run %s", e.RunKind, e.RunID)
	case RunEnd:
		if e.Outcome == "" {
			return "run " + e.RunID + " ended"
		}
		return "outcome: " + e.Outcome
	case StageStart:
		return "started"
	case StageEnd:
		if e.Detail == "" {
			return e.Status
		}
		return e.Status + ": " + e.Detail
	case ModelCall:
		s := fmt.Sprintf("%s %s/%s %d→%d tok", e.Purpose, e.Provider, e.Model, e.InputTokens, e.OutputTokens)
		if e.CostUSD > 0 {
			s += fmt.Sprintf(" $%.4f", e.CostUSD)
		}
		if failed {
			s += " FAILED: " + e.Error
		}
		return s
	case ToolCall:
		s := strings.TrimSpace(e.Command + " " + strings.Join(e.Args, " "))
		if failed {
			code := 0
			if e.ExitCode != nil {
				code = *e.ExitCode
			}
			s = fmt.Sprintf("%s [exit %d]", s, code)
		}
		return s
	case Approval:
		s := e.Decision + " by " + e.Approver
		if e.Method != "" {
			s += " (" + e.Method + ")"
		}
		return s
	case FixRound:
		return fmt.Sprintf("round %d/%d: %s", e.Round, e.Max, e.Detail)
	case ModelRetry:
		return fmt.Sprintf("%s attempt %d/%d failed (%s); retry in %s", e.Provider, e.Round, e.Max, e.Error,
			(time.Duration(e.DurationMS) * time.Millisecond).Round(100*time.Millisecond))
	case Alert:
		s := e.Alarm + " → " + e.Status
		if e.Service != "" {
			s += " (" + e.Service + ")"
		}
		return s
	case AgentStep:
		s := fmt.Sprintf("step %d/%d %s %s", e.Round, e.Max, e.Action, strings.Join(e.Args, " "))
		if failed {
			s += " ERROR: " + e.Error
		} else if e.ResultBytes > 0 {
			s += fmt.Sprintf(" → %d bytes", e.ResultBytes)
		}
		return s
	}
	return e.Detail
}

func clip(s string, n int) string {
	if r := []rune(s); len(r) > n {
		return string(r[:n-1]) + "…"
	}
	return s
}

func fmtDur(d time.Duration) string {
	switch {
	case d < time.Second:
		return fmt.Sprintf("%dms", d.Milliseconds())
	case d < time.Minute:
		return fmt.Sprintf("%.1fs", d.Seconds())
	default:
		return fmt.Sprintf("%dm%02ds", int(d.Minutes()), int(d.Seconds())%60)
	}
}
