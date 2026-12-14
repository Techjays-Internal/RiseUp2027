// Package execx runs external commands with a hard timeout that kills the whole
// process group (Terraform and its provider plugins), captures output, and
// optionally streams it to a log.
package execx

import (
	"bytes"
	"context"
	"errors"
	"fmt"
	"io"
	"os"
	"os/exec"
	"strings"
	"sync"
	"syscall"
	"time"
)

// Cmd describes one command invocation.
type Cmd struct {
	Name    string
	Args    []string
	Dir     string
	Env     []string // added to the current environment
	Stdin   io.Reader
	Timeout time.Duration
	Log     io.Writer // optional: also stream combined output here
	// Interrupt, when closed, sends SIGINT to the command itself (not its process group) so it
	// can stop gracefully (Terraform finishes in-flight operations, saves state and releases its
	// lock). The command is then waited for; the timeout and ctx still kill the whole group.
	Interrupt <-chan struct{}
}

// Result holds captured output.
type Result struct {
	Stdout   string
	Stderr   string
	ExitCode int
	Duration time.Duration
}

// ErrTimeout is returned when the command exceeded its timeout and was killed.
var ErrTimeout = errors.New("command timed out and was killed")

// ErrInterrupted is returned when the command was sent SIGINT through Cmd.Interrupt and then
// exited on its own (whatever its exit code).
var ErrInterrupted = errors.New("command was interrupted and stopped")

// Observer receives every finished command (the run trace). It travels in the context
// (WithObserver), so every call site is covered without passing it around; it must be safe for
// concurrent use and must not block.
type Observer func(c Cmd, res Result, err error)

type observerKey struct{}

// WithObserver returns ctx carrying o: every Run under ctx reports to it.
func WithObserver(ctx context.Context, o Observer) context.Context {
	return context.WithValue(ctx, observerKey{}, o)
}

// ObserverFrom returns the Observer ctx carries (nil when none).
func ObserverFrom(ctx context.Context) Observer {
	o, _ := ctx.Value(observerKey{}).(Observer)
	return o
}

// Run executes c. A non-zero exit returns an error that includes the tail of stderr.
func Run(ctx context.Context, c Cmd) (Result, error) {
	start := time.Now()
	res, err := run(ctx, c)
	if o := ObserverFrom(ctx); o != nil {
		if res.Duration == 0 {
			res.Duration = time.Since(start)
		}
		o(c, res, err)
	}
	return res, err
}

func run(ctx context.Context, c Cmd) (Result, error) {
	if c.Timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, c.Timeout)
		defer cancel()
	}
	cmd := exec.Command(c.Name, c.Args...) // #nosec G204 -- argv exec without a shell; callers pass fixed tool names (terraform, aws, kubectl, docker, ...) and model-chosen arguments only through the triage allowlists
	cmd.Dir = c.Dir
	cmd.Env = append(os.Environ(), c.Env...)
	cmd.Stdin = c.Stdin
	cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
	out, errb := &cappedBuffer{limit: maxOutput}, &cappedBuffer{limit: maxOutput}
	if c.Log != nil {
		cmd.Stdout = io.MultiWriter(out, c.Log)
		cmd.Stderr = io.MultiWriter(errb, c.Log)
	} else {
		cmd.Stdout, cmd.Stderr = out, errb
	}
	start := time.Now()
	if err := cmd.Start(); err != nil {
		return Result{}, fmt.Errorf("start %s: %w", c.Name, err)
	}
	done := make(chan error, 1)
	go func() { done <- cmd.Wait() }()

	var err error
	interrupt, interrupted := c.Interrupt, false
wait:
	for {
		select {
		case err = <-done:
			break wait
		case <-interrupt:
			interrupt, interrupted = nil, true                // signal once
			_ = syscall.Kill(cmd.Process.Pid, syscall.SIGINT) // the command only: it stops its own children
		case <-ctx.Done():
			_ = syscall.Kill(-cmd.Process.Pid, syscall.SIGKILL) // whole process group
			<-done
			err = ErrTimeout
			break wait
		}
	}
	res := Result{Stdout: out.String(), Stderr: errb.String(), Duration: time.Since(start)}
	if cmd.ProcessState != nil {
		res.ExitCode = cmd.ProcessState.ExitCode()
	}
	if errors.Is(err, ErrTimeout) {
		return res, fmt.Errorf("%s %s: %w after %s", c.Name, first(c.Args), ErrTimeout, c.Timeout)
	}
	if interrupted {
		return res, fmt.Errorf("%s %s: %w (exit %d)", c.Name, first(c.Args), ErrInterrupted, res.ExitCode)
	}
	if err != nil {
		return res, fmt.Errorf("%s %s failed (exit %d): %s", c.Name, first(c.Args), res.ExitCode, Tail(res.Stderr+res.Stdout, 25))
	}
	return res, nil
}

// maxOutput caps the captured stdout and stderr of one command (each); a variable for tests.
var maxOutput = 16 << 20

// cappedBuffer keeps the first limit bytes written to it and counts the rest, so a runaway
// command cannot exhaust memory before its timeout (SEC-16). Writes never fail: the command
// keeps running and a streaming Log still receives everything.
type cappedBuffer struct {
	buf     bytes.Buffer
	limit   int
	dropped int64
}

func (b *cappedBuffer) Write(p []byte) (int, error) {
	if room := b.limit - b.buf.Len(); room < len(p) {
		room = max(room, 0)
		b.buf.Write(p[:room])
		b.dropped += int64(len(p) - room)
		return len(p), nil
	}
	return b.buf.Write(p)
}

// String returns the captured output, ending in a truncation marker when bytes were dropped.
func (b *cappedBuffer) String() string {
	if b.dropped == 0 {
		return b.buf.String()
	}
	limit := fmt.Sprintf("%d bytes", b.limit)
	if b.limit >= 1<<20 && b.limit%(1<<20) == 0 {
		limit = fmt.Sprintf("%d MiB", b.limit>>20)
	}
	return b.buf.String() + fmt.Sprintf("\n[output truncated: %d byte(s) over the %s capture limit]\n", b.dropped, limit)
}

// Tail returns the last n non-empty lines of s.
func Tail(s string, n int) string {
	var lines []string
	for _, l := range strings.Split(strings.TrimSpace(s), "\n") {
		if strings.TrimSpace(l) != "" {
			lines = append(lines, l)
		}
	}
	if len(lines) > n {
		lines = lines[len(lines)-n:]
	}
	return strings.Join(lines, "\n")
}

func first(a []string) string {
	if len(a) == 0 {
		return ""
	}
	return a[0]
}

// StopKind is what a stop request did.
type StopKind int

const (
	// StopNow cancelled the run at once: no graceful section was active, so running commands are
	// killed (process group) as before.
	StopNow StopKind = iota
	// StopGraceful sent the command of the active graceful section an interrupt (SIGINT): it
	// finishes its in-flight work and exits; the run carries on to clean up.
	StopGraceful
	// StopForced cancelled the run after a graceful stop was already requested (second request).
	StopForced
)

// Stopper turns stop requests (Ctrl+C in the CLI, q in the full-screen UI) into a graceful stop
// while a command that supports one runs (terraform apply), and into a hard stop otherwise or
// on the next request. It travels in the run's context (WithStopper / StopperFrom).
type Stopper struct {
	mu        sync.Mutex
	cancel    context.CancelFunc
	soft      chan struct{} // the active section's interrupt; closed on the first request
	onSoft    func()        // called once when a graceful stop is requested (outside the lock)
	active    bool
	requested bool // a graceful stop was requested in the current section
	forced    bool
}

type stopperKey struct{}

// NewStopper returns a context cancelled by a hard stop (or by parent) and its Stopper.
func NewStopper(parent context.Context) (context.Context, *Stopper) {
	ctx, cancel := context.WithCancel(parent)
	s := &Stopper{cancel: cancel}
	return context.WithValue(ctx, stopperKey{}, s), s
}

// StopperFrom returns the Stopper of ctx (nil when the run has none: a plain cancel stops it).
func StopperFrom(ctx context.Context) *Stopper {
	s, _ := ctx.Value(stopperKey{}).(*Stopper)
	return s
}

// Request asks the run to stop. Inside a graceful section the first request interrupts the
// section's command (StopGraceful); any other request cancels the run (StopNow, or StopForced
// after a graceful request).
func (s *Stopper) Request() StopKind {
	s.mu.Lock()
	if s.active && !s.requested && !s.forced {
		s.requested = true
		close(s.soft)
		note := s.onSoft
		s.mu.Unlock()
		if note != nil {
			note()
		}
		return StopGraceful
	}
	kind := StopNow
	if s.requested {
		kind = StopForced
	}
	s.forced = true
	s.mu.Unlock()
	s.cancel()
	return kind
}

// Force cancels the run at once (SIGTERM, Q in the UI): running commands are killed.
func (s *Stopper) Force() {
	s.mu.Lock()
	s.forced = true
	s.mu.Unlock()
	s.cancel()
}

// Graceful starts a section in which the first stop request interrupts instead of cancelling.
// It returns the channel to pass as Cmd.Interrupt and a function that ends the section;
// onSoft (optional) is called when a graceful stop is requested. Sections do not nest.
func (s *Stopper) Graceful(onSoft func()) (<-chan struct{}, func()) {
	s.mu.Lock()
	defer s.mu.Unlock()
	s.soft, s.onSoft, s.active, s.requested = make(chan struct{}), onSoft, true, false
	soft := s.soft
	return soft, func() {
		s.mu.Lock()
		s.active, s.onSoft = false, nil
		s.mu.Unlock()
	}
}

// Stopping reports whether a graceful stop is in progress (requested in the active section).
func (s *Stopper) Stopping() bool {
	s.mu.Lock()
	defer s.mu.Unlock()
	return s.active && s.requested && !s.forced
}
