package tui

import (
	"context"
	"io"
	"strings"
	"sync"

	tea "github.com/charmbracelet/bubbletea"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/pipeline"
)

// Action is what the UI asks the pipeline to do.
type Action string

const (
	ActionDeploy  Action = "deploy"
	ActionDestroy Action = "destroy"
	ActionApply   Action = "apply"  // approve and apply the latest prepared plan
	ActionTriage  Action = "triage" // triage an unhealthy deployment with an approved runbook
)

// Request is one pipeline invocation started from the UI.
type Request struct {
	Action     Action
	Target     string // app name or repository path (as for `infra-pilot deploy <repo|app>`)
	ConfigPath string // infra-pilot.yaml, or infra-pilot.aws.yaml in real-AWS mode
	AWS        bool
}

// Hooks connect a running pipeline to the UI.
type Hooks struct {
	Log     io.Writer            // the concise CLI output, shown in the log pane
	Event   func(pipeline.Event) // structured progress (safe for concurrent use)
	Approve pipeline.ApproveFunc // asks the human on the approval screen
	// DecideStop asks keep or destroy on the decision screen after an apply was stopped.
	DecideStop pipeline.DecideStopFunc
}

// Runner runs the pipeline in-process (cmd/infra-pilot wires it to the deploy/destroy flows).
// It returns the detailed log of the command (last.log) and the command's error.
type Runner func(ctx context.Context, req Request, h Hooks) (logPath string, err error)

// Messages from the pipeline goroutine to the model.
type (
	eventMsg    struct{ e pipeline.Event }
	logMsg      struct{ line string }
	approvalMsg struct {
		req   pipeline.ApprovalRequest
		reply chan<- bool
	}
	decideMsg struct {
		info  pipeline.StopInfo
		reply chan<- pipeline.StopDecision
	}
	doneMsg struct {
		logPath string
		err     error
	}
)

// job is a pipeline run in progress. The pipeline goroutine sends messages on ch; the model
// reads them one at a time (listen) so updates stay on the Bubble Tea loop.
type job struct {
	req    Request
	ctx    context.Context
	cancel context.CancelFunc
	stop   *execx.Stopper // q twice: graceful stop during terraform apply, else cancel; Q forces
	ch     chan tea.Msg
	done   chan struct{}
}

// startJob launches the runner. Sends stop once ctx is cancelled (the UI quit), so the
// pipeline never blocks on a UI that is gone.
func startJob(parent context.Context, run Runner, req Request) *job {
	ctx, st := execx.NewStopper(parent)
	j := &job{req: req, ctx: ctx, cancel: st.Force, stop: st, ch: make(chan tea.Msg, 256), done: make(chan struct{})}
	send := func(m tea.Msg) {
		select {
		case j.ch <- m:
		case <-ctx.Done():
		}
	}
	lw := &lineWriter{send: func(s string) { send(logMsg{s}) }}
	h := Hooks{
		Log:   lw,
		Event: func(e pipeline.Event) { send(eventMsg{e}) },
		Approve: func(actx context.Context, r pipeline.ApprovalRequest) (bool, error) {
			reply := make(chan bool, 1)
			send(approvalMsg{req: r, reply: reply})
			select {
			case ok := <-reply:
				return ok, nil
			case <-actx.Done():
				return false, actx.Err() // interrupted: never an approval
			}
		},
		DecideStop: func(dctx context.Context, info pipeline.StopInfo) (pipeline.StopDecision, error) {
			reply := make(chan pipeline.StopDecision, 1)
			send(decideMsg{info: info, reply: reply})
			select {
			case d := <-reply:
				return d, nil
			case <-dctx.Done():
				return pipeline.StopKeep, dctx.Err() // stopped while deciding: keep, never destroy
			}
		},
	}
	go func() {
		logPath, err := run(ctx, req, h)
		lw.flush()
		close(j.done)
		send(doneMsg{logPath: logPath, err: err})
	}()
	return j
}

// listen waits for the next message of the job.
func (j *job) listen() tea.Cmd {
	return func() tea.Msg { return <-j.ch }
}

// lineWriter turns the concise output into log lines.
type lineWriter struct {
	mu   sync.Mutex
	buf  []byte
	send func(string)
}

func (w *lineWriter) Write(b []byte) (int, error) {
	w.mu.Lock()
	w.buf = append(w.buf, b...)
	var lines []string
	for {
		i := strings.IndexByte(string(w.buf), '\n')
		if i < 0 {
			break
		}
		lines = append(lines, strings.TrimRight(string(w.buf[:i]), "\r"))
		w.buf = w.buf[i+1:]
	}
	w.mu.Unlock()
	for _, l := range lines { // outside the lock: send may block until the UI reads
		w.send(l)
	}
	return len(b), nil
}

func (w *lineWriter) flush() {
	w.mu.Lock()
	rest := string(w.buf)
	w.buf = nil
	w.mu.Unlock()
	if strings.TrimSpace(rest) != "" {
		w.send(rest)
	}
}
