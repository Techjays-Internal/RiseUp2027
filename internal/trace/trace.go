// Package trace writes the step-by-step trace of a run: trace.jsonl in the run directory, one
// JSON object per line (run start/end, stages, every model call, every tool process, approvals,
// self-healing rounds and alarms seen by `infra-pilot watch`). Secrets are redacted before
// anything is written, and writing the trace never fails a run: errors only switch the trace off.
package trace

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/prompts"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/term"
)

// File is the trace file name inside a run directory.
const File = "trace.jsonl"

// FullEnv is the environment variable that, set to 1, also writes full (redacted) prompts and
// responses to trace/<seq>-*.
const FullEnv = "INFRA_PILOT_TRACE_FULL"

// Event types.
const (
	RunStart   = "run.start"
	RunEnd     = "run.end"
	StageStart = "stage.start"
	StageEnd   = "stage.end"
	ModelCall  = "model.call"
	ModelRetry = "model.retry"
	ToolCall   = "tool.call"
	Approval   = "approval"
	FixRound   = "fix.round"
	AgentStep  = "agent.step"
	Alert      = "alert"
)

// Event is one trace line. Only the fields of its type are set.
type Event struct {
	TS    time.Time `json:"ts"`
	Seq   int       `json:"seq"`
	Type  string    `json:"type"`
	Stage string    `json:"stage,omitempty"`

	RunID   string `json:"run_id,omitempty"`   // run.start, run.end
	RunKind string `json:"run_kind,omitempty"` // run.start
	Outcome string `json:"outcome,omitempty"`  // run.end

	Status string `json:"status,omitempty"` // stage.end
	Detail string `json:"detail,omitempty"` // stage.end, fix.round, approval

	Provider     string  `json:"provider,omitempty"` // model.call
	Model        string  `json:"model,omitempty"`
	Effort       string  `json:"effort,omitempty"`
	Purpose      string  `json:"purpose,omitempty"`
	InputTokens  int     `json:"input_tokens,omitempty"`
	OutputTokens int     `json:"output_tokens,omitempty"`
	CostUSD      float64 `json:"cost_usd,omitempty"`
	Prompt       string  `json:"prompt,omitempty"`   // redacted, truncated
	Response     string  `json:"response,omitempty"` // redacted, truncated

	Command     string   `json:"command,omitempty"` // tool.call
	Args        []string `json:"args,omitempty"`
	Dir         string   `json:"dir,omitempty"`
	ExitCode    *int     `json:"exit_code,omitempty"`
	StdoutBytes int      `json:"stdout_bytes,omitempty"`
	StderrBytes int      `json:"stderr_bytes,omitempty"`

	Method   string `json:"method,omitempty"` // approval
	Approver string `json:"approver,omitempty"`
	Decision string `json:"decision,omitempty"`

	Round int `json:"round,omitempty"` // fix.round; agent.step: the step number
	Max   int `json:"max,omitempty"`

	Action      string `json:"action,omitempty"`       // agent.step: the tool called, or "finish"
	Thought     string `json:"thought,omitempty"`      // agent.step: the model's stated reason (redacted, truncated)
	ResultBytes int    `json:"result_bytes,omitempty"` // agent.step

	Alarm   string `json:"alarm,omitempty"`   // alert: the CloudWatch alarm name
	Service string `json:"service,omitempty"` // alert: the service the alarm belongs to

	DurationMS int64  `json:"duration_ms,omitempty"`
	OK         *bool  `json:"ok,omitempty"`
	Error      string `json:"error,omitempty"`
}

// summaryLen bounds prompt/response/detail summaries.
const summaryLen = 300

// maxBuffered bounds the events kept before a run directory exists (commands without a run).
const maxBuffered = 1000

// Tracer writes the trace of the current run. One Tracer serves a whole command: it buffers
// events until the first run directory is opened, and switches files when a later run (a
// self-healing round) opens its own. All methods are safe on a nil Tracer and concurrently.
type Tracer struct {
	mu      sync.Mutex
	f       *os.File
	dir     string
	root    string
	runID   string
	outcome string
	seq     int
	started time.Time
	pending []Event
	active  []string // stages in progress, in start order
	full    bool
	now     func() time.Time
}

type tracerKey struct{}

// newTracer returns a tracer (no file until Open).
func newTracer() *Tracer {
	return &Tracer{full: os.Getenv(FullEnv) == "1", now: time.Now}
}

// With returns ctx carrying a new Tracer, also observing every command run through execx.
func With(ctx context.Context) (context.Context, *Tracer) {
	t := newTracer()
	ctx = context.WithValue(ctx, tracerKey{}, t)
	ctx = llm.WithRetryObserver(ctx, t.ModelRetry)
	return execx.WithObserver(ctx, t.Tool), t
}

// From returns the Tracer of ctx (nil when none: every method is then a no-op).
func From(ctx context.Context) *Tracer {
	if ctx == nil {
		return nil
	}
	t, _ := ctx.Value(tracerKey{}).(*Tracer)
	return t
}

// Open starts the trace of run id in dir (the run directory). Events recorded before the first
// Open are written into it; a previous run's trace is closed with run.end.
func (t *Tracer) Open(dir, id, kind string) {
	if t == nil {
		return
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	if t.dir == dir {
		return
	}
	t.closeLocked()
	f, err := os.OpenFile(filepath.Join(dir, File), os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0o600) // #nosec G304 -- dir is the run directory created by infra-pilot
	if err != nil {
		return
	}
	t.f, t.dir, t.runID, t.outcome, t.seq = f, dir, id, "", 0
	// <root>/.infra-pilot/runs/<app>/<id>
	t.root = filepath.Dir(filepath.Dir(filepath.Dir(filepath.Dir(dir))))
	start := t.now()
	if len(t.pending) > 0 && t.pending[0].TS.Before(start) {
		start = t.pending[0].TS
	}
	t.started = start
	_ = t.writeLocked(Event{TS: start, Type: RunStart, RunID: id, RunKind: kind})
	pend := t.pending
	t.pending = nil
	for _, e := range pend {
		_ = t.writeLocked(e)
	}
}

// Outcome records the run's outcome for the run.end line.
func (t *Tracer) Outcome(id, outcome string) {
	if t == nil {
		return
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	if id == "" || id == t.runID {
		t.outcome = outcome
	}
}

// Close writes run.end and closes the file.
func (t *Tracer) Close() {
	if t == nil {
		return
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	t.closeLocked()
}

func (t *Tracer) closeLocked() {
	if t.f == nil {
		return
	}
	now := t.now()
	_ = t.writeLocked(Event{TS: now, Type: RunEnd, RunID: t.runID, Outcome: t.outcome, DurationMS: now.Sub(t.started).Milliseconds()})
	_ = t.f.Close()
	t.f, t.dir, t.active = nil, "", nil
}

// StageStart records the start of a stage (it becomes the current stage).
func (t *Tracer) StageStart(name string) {
	if t == nil {
		return
	}
	t.mu.Lock()
	t.active = append(t.active, name)
	t.mu.Unlock()
	_ = t.record(Event{Type: StageStart, Stage: name})
}

// StageEnd records the end of a stage.
func (t *Tracer) StageEnd(name, status, detail string, d time.Duration) {
	if t == nil {
		return
	}
	t.mu.Lock()
	for i := len(t.active) - 1; i >= 0; i-- {
		if t.active[i] == name {
			t.active = append(t.active[:i:i], t.active[i+1:]...)
			break
		}
	}
	t.mu.Unlock()
	_ = t.record(Event{Type: StageEnd, Stage: name, Status: status, Detail: summary(detail, summaryLen), DurationMS: d.Milliseconds()})
}

// FixRound records the start of a self-healing round.
func (t *Tracer) FixRound(round, max int, detail string) {
	_ = t.record(Event{Type: FixRound, Round: round, Max: max, Detail: summary(detail, summaryLen)})
}

// Approval records an approval decision (approved | declined).
func (t *Tracer) Approval(method, approver, decision, detail string) {
	_ = t.record(Event{Type: Approval, Method: method, Approver: approver, Decision: decision, Detail: summary(detail, summaryLen)})
}

// Alert records a monitoring alarm that changed state (`infra-pilot watch`): its name, new state
// (Status), the service it belongs to and the reason the monitoring system gave.
func (t *Tracer) Alert(alarm, state, service, reason string) {
	_ = t.record(Event{Type: Alert, Alarm: alarm, Status: state, Service: service, Detail: summary(remediate.Redact(reason), summaryLen)})
}

// AgentStepDone records one step of a tool-calling loop: the tool the model chose, its
// arguments (redacted), the model's stated reason, and the result size or error.
func (t *Tracer) AgentStepDone(n, max int, action string, args []string, thought string, resultBytes int, d time.Duration, err string) {
	ok := err == ""
	_ = t.record(Event{Type: AgentStep, Round: n, Max: max, Action: action, Args: redactArgs(args),
		Thought: summary(remediate.Redact(thought), summaryLen), ResultBytes: resultBytes, DurationMS: d.Milliseconds(),
		OK: &ok, Error: summary(remediate.Redact(err), summaryLen)})
}

// ModelRetry records a failed model call that is about to be retried (an llm.RetryObserver): the
// attempt that failed (Round) of Max, the error and the wait before the next attempt.
func (t *Tracer) ModelRetry(e llm.RetryEvent) {
	if t == nil {
		return
	}
	ok := false
	_ = t.record(Event{Type: ModelRetry, Provider: e.Provider, Round: e.Attempt, Max: e.Max, OK: &ok,
		DurationMS: e.Wait.Milliseconds(), Error: summary(remediate.Redact(term.FirstLine(e.Err.Error())), summaryLen)})
}

// Tool records one finished command (an execx.Observer).
func (t *Tracer) Tool(c execx.Cmd, res execx.Result, err error) { t.ToolAt(time.Time{}, c, res, err) }

// ToolAt records one command that finished at the time at (zero: now). Commands run in parallel
// are recorded after their section, in a fixed order, with the time each one finished.
func (t *Tracer) ToolAt(at time.Time, c execx.Cmd, res execx.Result, err error) {
	if t == nil {
		return
	}
	ok := err == nil
	code := res.ExitCode
	e := Event{TS: at, Type: ToolCall, Command: filepath.Base(c.Name), Args: redactArgs(c.Args), DurationMS: res.Duration.Milliseconds(),
		ExitCode: &code, OK: &ok, StdoutBytes: len(res.Stdout), StderrBytes: len(res.Stderr)}
	if err != nil {
		e.Error = summary(term.FirstLine(err.Error()), summaryLen)
	}
	t.mu.Lock()
	e.Dir = t.relLocked(c.Dir)
	t.mu.Unlock()
	_ = t.record(e)
}

// record stamps e (time, current stage) and writes it, or buffers it before the first Open.
// It returns the line's seq (0 when buffered or not written).
func (t *Tracer) record(e Event) int {
	if t == nil {
		return 0
	}
	t.mu.Lock()
	defer t.mu.Unlock()
	if e.TS.IsZero() {
		e.TS = t.now()
	}
	if e.Stage == "" && len(t.active) > 0 {
		e.Stage = t.active[len(t.active)-1]
	}
	if t.f == nil {
		if len(t.pending) < maxBuffered {
			t.pending = append(t.pending, e)
		}
		return 0
	}
	return t.writeLocked(e)
}

func (t *Tracer) writeLocked(e Event) int {
	if t.f == nil {
		return 0
	}
	t.seq++
	e.Seq = t.seq
	b, err := json.Marshal(e)
	if err != nil {
		return 0
	}
	if _, err := t.f.Write(append(b, '\n')); err != nil { // never fail the run: stop tracing
		_ = t.f.Close()
		t.f = nil
		return 0
	}
	return e.Seq
}

// writeFull saves the full redacted prompt and response of a model call (FullEnv only).
func (t *Tracer) writeFull(seq int, prompt string, resp []byte) {
	t.mu.Lock()
	dir := t.dir
	t.mu.Unlock()
	if dir == "" {
		return
	}
	d := filepath.Join(dir, "trace")
	if os.MkdirAll(d, 0o700) != nil {
		return
	}
	_ = os.WriteFile(filepath.Join(d, fmt.Sprintf("%04d-prompt.txt", seq)), []byte(remediate.Redact(prompt)), 0o600)
	if resp != nil {
		_ = os.WriteFile(filepath.Join(d, fmt.Sprintf("%04d-response.json", seq)), []byte(remediate.Redact(string(resp))), 0o600)
	}
}

func (t *Tracer) relLocked(dir string) string {
	if dir == "" {
		return "."
	}
	if t.root != "" {
		if r, err := filepath.Rel(t.root, dir); err == nil && !strings.HasPrefix(r, "..") {
			return r
		}
	}
	if home, err := os.UserHomeDir(); err == nil && strings.HasPrefix(dir, home) {
		return "~" + strings.TrimPrefix(dir, home)
	}
	return dir
}

// ---------------------------------------------------------------- model calls

// Model wraps an AI provider so every call is traced to the Tracer in the call's context
// (calls without one pass straight through). effort is the configured default effort.
func Model(p llm.Provider, effort string) llm.Provider {
	if p == nil {
		return nil
	}
	if _, ok := p.(*model); ok {
		return p
	}
	return &model{Provider: p, effort: effort}
}

type model struct {
	llm.Provider
	effort string
}

func (m *model) Complete(ctx context.Context, r llm.Request) (*llm.Response, error) {
	t := From(ctx)
	if t == nil {
		return m.Provider.Complete(ctx, r)
	}
	start := t.now()
	resp, err := m.Provider.Complete(ctx, r)
	effort := r.Effort
	if effort == "" {
		effort = m.effort
	}
	ok := err == nil
	e := Event{Type: ModelCall, Provider: m.Name(), Effort: effort, Purpose: purpose(r.System), OK: &ok,
		Prompt: summary(r.Prompt, summaryLen), DurationMS: t.now().Sub(start).Milliseconds()}
	var raw []byte
	if resp != nil {
		if resp.Provider != "" {
			e.Provider = resp.Provider
		}
		e.Model, e.InputTokens, e.OutputTokens, e.CostUSD = resp.Model, resp.InputTokens, resp.OutputTokens, resp.CostUSD
		if resp.Duration > 0 {
			e.DurationMS = resp.Duration.Milliseconds()
		}
		raw = resp.JSON
		e.Response = summary(string(resp.JSON), summaryLen)
	}
	if err != nil {
		e.Error = summary(term.FirstLine(err.Error()), summaryLen)
	}
	if seq := t.record(e); seq > 0 && t.full {
		t.writeFull(seq, "# System\n"+r.System+"\n\n# Prompt\n"+r.Prompt, raw)
	}
	return resp, err
}

// purpose names a model call from its system prompt.
func purpose(system string) string {
	for _, p := range []struct{ name, prompt string }{
		{"repair", prompts.Repair}, {"remediate", prompts.Remediate}, {"spec", prompts.Spec},
		{"generate", prompts.Generate}, {"review", prompts.Review}, {"diagnose", prompts.Diagnose},
		{"target", prompts.Target}, {"dockerfile", prompts.Dockerfile}, {"triage", prompts.Triage},
	} {
		if p.prompt != "" && strings.HasPrefix(system, p.prompt) {
			return p.name
		}
	}
	if strings.Contains(strings.ToLower(system), "lesson") {
		return "learn"
	}
	return "other"
}

// ---------------------------------------------------------------- redaction

// summary redacts secrets, flattens whitespace and truncates s to n characters.
func summary(s string, n int) string {
	s = strings.Join(strings.Fields(remediate.Redact(s)), " ")
	if r := []rune(s); len(r) > n {
		s = string(r[:n]) + "…"
	}
	return s
}

// maxArgLen and maxArgs collapse long command lines.
const (
	maxArgLen = 120
	maxArgs   = 24
)

// redactArgs redacts secrets in command arguments and collapses long ones.
func redactArgs(args []string) []string {
	out := make([]string, 0, min(len(args), maxArgs+1))
	for i, a := range args {
		if i == maxArgs {
			out = append(out, fmt.Sprintf("…(+%d args)", len(args)-maxArgs))
			break
		}
		a = remediate.Redact(a)
		if i > 0 && secretFlag(args[i-1]) {
			a = "[REDACTED]"
		}
		if r := []rune(a); len(r) > maxArgLen {
			a = fmt.Sprintf("%s…(%d chars)", string(r[:maxArgLen]), len(r))
		}
		out = append(out, a)
	}
	return out
}

// secretFlag reports whether a flag's value (the next argument) is a secret.
func secretFlag(flag string) bool {
	if !strings.HasPrefix(flag, "-") {
		return false
	}
	f := strings.ToLower(flag)
	for _, k := range []string{"password", "passwd", "secret", "token", "api-key", "apikey", "private-key", "credential"} {
		if strings.Contains(f, k) {
			return true
		}
	}
	return false
}
