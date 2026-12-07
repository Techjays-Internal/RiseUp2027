package llm

import (
	"context"
	"errors"
	"fmt"
	"io"
	"math/rand/v2"
	"os"
	"regexp"
	"strconv"
	"strings"
	"syscall"
	"time"

	"infra-pilot/internal/execx"
)

// DefaultRetryDelays is the base wait before retry 1, 2, ... (the last value repeats). Each wait
// gets ±20% jitter so concurrent runs that failed together do not retry together.
var DefaultRetryDelays = []time.Duration{10 * time.Second, 30 * time.Second}

// ErrBadOutput marks a response that arrived but cannot be used (invalid schema, undecodable or
// non-JSON output). Retrying the same request does not fix it, so it is never retried.
var ErrBadOutput = errors.New("unusable model output")

// HTTPError is a non-2xx answer from a model endpoint.
type HTTPError struct {
	Provider string
	Status   int
	Body     string
}

func (e *HTTPError) Error() string {
	return fmt.Sprintf("%s: HTTP %d: %s", e.Provider, e.Status, e.Body)
}

// RetryEvent describes one retry about to happen.
type RetryEvent struct {
	Provider string
	Attempt  int // the attempt that failed (1-based)
	Max      int // maximum attempts
	Wait     time.Duration
	Err      error
}

// RetryObserver is told about every retry (the run trace). It travels in the context
// (WithRetryObserver); it must be safe for concurrent use and must not block.
type RetryObserver func(RetryEvent)

type retryObserverKey struct{}

// WithRetryObserver returns ctx carrying o: every retry under ctx reports to it.
func WithRetryObserver(ctx context.Context, o RetryObserver) context.Context {
	return context.WithValue(ctx, retryObserverKey{}, o)
}

// Retry retries a provider call after a transient failure (timeouts, HTTP 429/5xx, overload,
// dropped or refused connections) with backoff and jitter. It never retries once ctx is done, after
// a cancellation, after a client error (4xx other than 429) or after unusable output.
type Retry struct {
	Provider
	Attempts int             // total attempts, at least 1
	Delays   []time.Duration // base waits; nil = DefaultRetryDelays
	Log      io.Writer       // one line per retry; nil = stderr
	// Sleep and Jitter are injectable for tests.
	Sleep  func(context.Context, time.Duration) error
	Jitter func(time.Duration) time.Duration
}

// WithRetry wraps p with Retry (attempts <= 1 returns p unchanged).
func WithRetry(p Provider, attempts int) Provider {
	if p == nil || attempts <= 1 {
		return p
	}
	return &Retry{Provider: p, Attempts: attempts}
}

// WithRetryLog returns p with its retry lines written to w (p unchanged when it does not retry).
func WithRetryLog(p Provider, w io.Writer) Provider {
	r, ok := p.(*Retry)
	if !ok || w == nil {
		return p
	}
	c := *r
	c.Log = w
	return &c
}

func (r *Retry) Complete(ctx context.Context, req Request) (*Response, error) {
	max := max(r.Attempts, 1)
	for attempt := 1; ; attempt++ {
		resp, err := r.Provider.Complete(ctx, req)
		if err == nil || attempt >= max || ctx.Err() != nil || !Retryable(err) {
			return resp, err
		}
		d := r.wait(attempt)
		ev := RetryEvent{Provider: r.Name(), Attempt: attempt, Max: max, Wait: d, Err: err}
		if o, _ := ctx.Value(retryObserverKey{}).(RetryObserver); o != nil {
			o(ev)
		}
		log := r.Log
		if log == nil {
			log = os.Stderr
		}
		msg, _, _ := strings.Cut(strings.TrimSpace(err.Error()), "\n")
		fmt.Fprintf(log, "    [ai] transient failure (%s); attempt %d/%d failed, retrying in %s\n", msg, attempt, max, d.Round(100*time.Millisecond))
		sleep := r.Sleep
		if sleep == nil {
			sleep = sleepCtx
		}
		if serr := sleep(ctx, d); serr != nil {
			return resp, err
		}
	}
}

// wait returns the jittered delay before retry n (1-based).
func (r *Retry) wait(n int) time.Duration {
	delays := r.Delays
	if len(delays) == 0 {
		delays = DefaultRetryDelays
	}
	d := delays[min(n, len(delays))-1]
	if r.Jitter != nil {
		return r.Jitter(d)
	}
	return jitter(d)
}

// jitter returns d ±20%.
func jitter(d time.Duration) time.Duration {
	if d <= 0 {
		return 0
	}
	spread := int64(d) * 2 / 5
	return d - time.Duration(spread/2) + time.Duration(rand.Int64N(spread+1)) // #nosec G404 -- jitter, not security
}

func sleepCtx(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

var (
	statusRx    = regexp.MustCompile(`(?i)(?:HTTP|status|API Error:?)\s*(\d{3})\b`)
	transientRx = regexp.MustCompile(`(?i)overloaded|rate.?limit|too many requests|timed out|provider_timeout|connection reset|connection refused|broken pipe|unexpected EOF|server closed|i/o timeout|Client\.Timeout exceeded`)
)

// retryStatus reports whether an HTTP status is worth retrying.
func retryStatus(s int) bool {
	switch s {
	case 429, 500, 502, 503, 504, 529:
		return true
	}
	return false
}

// Retryable reports whether a failed call is worth repeating.
func Retryable(err error) bool {
	switch {
	case err == nil, errors.Is(err, context.Canceled), errors.Is(err, ErrBadOutput):
		return false
	case errors.Is(err, execx.ErrTimeout), errors.Is(err, context.DeadlineExceeded),
		errors.Is(err, syscall.ECONNRESET), errors.Is(err, syscall.ECONNREFUSED):
		return true
	}
	var he *HTTPError
	if errors.As(err, &he) {
		return retryStatus(he.Status)
	}
	msg := err.Error()
	if m := statusRx.FindStringSubmatch(msg); m != nil {
		if s, _ := strconv.Atoi(m[1]); s >= 400 && s < 600 {
			return retryStatus(s)
		}
	}
	return transientRx.MatchString(msg)
}
