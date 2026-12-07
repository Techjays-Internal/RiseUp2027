package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

// scripted fails with errs in order, then succeeds.
type scripted struct {
	errs  []error
	calls int
}

func (s *scripted) Name() string { return "fake" }
func (s *scripted) Complete(context.Context, Request) (*Response, error) {
	s.calls++
	if s.calls <= len(s.errs) {
		return nil, s.errs[s.calls-1]
	}
	return &Response{JSON: json.RawMessage(`{}`)}, nil
}

// retrying wraps p with 3 attempts, recording waits instead of sleeping and without jitter.
func retrying(p Provider) (*Retry, *[]time.Duration, *bytes.Buffer) {
	var waits []time.Duration
	var log bytes.Buffer
	return &Retry{Provider: p, Attempts: 3, Log: &log,
		Sleep:  func(_ context.Context, d time.Duration) error { waits = append(waits, d); return nil },
		Jitter: func(d time.Duration) time.Duration { return d }}, &waits, &log
}

func TestRetryTransientThenSucceeds(t *testing.T) {
	for _, e := range []error{
		&HTTPError{Provider: "openai-compatible", Status: 504, Body: `{"error":{"message":"CLI request timed out"}}`},
		fmt.Errorf("claude-code: %w", execx.ErrTimeout),
		&HTTPError{Provider: "openai-compatible", Status: 429},
		&HTTPError{Provider: "openai-compatible", Status: 503},
		fmt.Errorf("call: %w", context.DeadlineExceeded),
		errors.New("claude-code: error_during_execution: API Error: 529 overloaded_error"),
		errors.New("upstream provider_timeout"),
		errors.New("rate limit reached"),
		errors.New("read tcp: connection reset by peer"),
		errors.New("dial tcp 127.0.0.1:8787: connect: connection refused"),
	} {
		f := &scripted{errs: []error{e, e}}
		r, waits, log := retrying(f)
		if _, err := r.Complete(context.Background(), Request{}); err != nil {
			t.Errorf("%v: want success on attempt 3, got %v", e, err)
			continue
		}
		if f.calls != 3 {
			t.Errorf("%v: calls = %d, want 3", e, f.calls)
		}
		if want := []time.Duration{10 * time.Second, 30 * time.Second}; fmt.Sprint(*waits) != fmt.Sprint(want) {
			t.Errorf("%v: waits = %v, want %v", e, *waits, want)
		}
		if strings.Count(log.String(), "retrying in") != 2 {
			t.Errorf("%v: each retry is logged: %q", e, log.String())
		}
	}
}

func TestRetryGivesUpAfterMaxAttempts(t *testing.T) {
	e := &HTTPError{Provider: "openai-compatible", Status: 504}
	f := &scripted{errs: []error{e, e, e, e}}
	r, waits, _ := retrying(f)
	_, err := r.Complete(context.Background(), Request{})
	var he *HTTPError
	if !errors.As(err, &he) || he.Status != 504 || f.calls != 3 || len(*waits) != 2 {
		t.Fatalf("3 attempts then the last error: calls %d waits %v err %v", f.calls, *waits, err)
	}
}

func TestRetrySkipsPermanentErrors(t *testing.T) {
	for _, e := range []error{
		&HTTPError{Provider: "openai-compatible", Status: 400, Body: "timed out"}, // the status decides
		&HTTPError{Provider: "openai-compatible", Status: 401},
		&HTTPError{Provider: "openai-compatible", Status: 404},
		errors.New("anthropic: HTTP 400: invalid request"),
		fmt.Errorf("call: %w", context.Canceled),
		fmt.Errorf("openai-compatible: response is not valid JSON: %w", ErrBadOutput),
		fmt.Errorf("openai-compatible: invalid schema: %w: %w", ErrBadOutput, &json.SyntaxError{}),
		Decode(&Response{JSON: json.RawMessage(`not json`)}, &struct{}{}),
		errors.New("claude-code: error_max_turns: stopped"),
	} {
		f := &scripted{errs: []error{e}}
		r, waits, _ := retrying(f)
		if _, err := r.Complete(context.Background(), Request{}); err == nil || f.calls != 1 || len(*waits) != 0 {
			t.Errorf("%v must not be retried (calls %d)", e, f.calls)
		}
	}
}

func TestRetryStopsWhenContextDone(t *testing.T) {
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	f := &scripted{errs: []error{&HTTPError{Status: 503}, &HTTPError{Status: 503}}}
	r, _, _ := retrying(f)
	if _, err := r.Complete(ctx, Request{}); err == nil || f.calls != 1 {
		t.Errorf("a cancelled run is not retried (calls %d)", f.calls)
	}

	// Cancelled during the wait: real sleep, stops at once.
	ctx, cancel = context.WithCancel(context.Background())
	f = &scripted{errs: []error{&HTTPError{Status: 503}, &HTTPError{Status: 503}}}
	r = &Retry{Provider: f, Attempts: 3, Delays: []time.Duration{time.Hour}, Log: &bytes.Buffer{}}
	go func() { time.Sleep(20 * time.Millisecond); cancel() }()
	start := time.Now()
	if _, err := r.Complete(ctx, Request{}); err == nil || f.calls != 1 || time.Since(start) > 5*time.Second {
		t.Fatalf("a cancelled run must stop waiting: calls %d err %v after %s", f.calls, err, time.Since(start))
	}
}

func TestRetryObserverAndJitter(t *testing.T) {
	var got []RetryEvent
	ctx := WithRetryObserver(context.Background(), func(e RetryEvent) { got = append(got, e) })
	f := &scripted{errs: []error{&HTTPError{Status: 502}}}
	r, _, _ := retrying(f)
	if _, err := r.Complete(ctx, Request{}); err != nil || len(got) != 1 || got[0].Attempt != 1 || got[0].Max != 3 || got[0].Wait != 10*time.Second {
		t.Fatalf("observer: %+v err %v", got, err)
	}
	for i := 0; i < 200; i++ {
		if d := jitter(10 * time.Second); d < 8*time.Second || d > 12*time.Second {
			t.Fatalf("jitter(10s) = %s, want 8s-12s", d)
		}
	}
	if d := (&Retry{Jitter: func(d time.Duration) time.Duration { return d }}).wait(5); d != 30*time.Second {
		t.Errorf("the last delay repeats: %s", d)
	}
}

func TestNewWrapsEveryProviderWithRetries(t *testing.T) {
	zero := 0
	for _, c := range []config.LLM{
		{Provider: "claude-code"},
		{Provider: "openai-compatible", BaseURL: "http://127.0.0.1:8787/v1", Model: "m"},
		{Provider: "anthropic"},
	} {
		p, err := New(c)
		if err != nil {
			t.Fatal(err)
		}
		r, ok := p.(*Retry)
		if !ok || r.Attempts != 3 {
			t.Errorf("%s: want 3 attempts by default, got %T %+v", c.Provider, p, p)
		}
		c.Retries = &zero
		if p, _ := New(c); p == nil {
			t.Fatal("nil provider")
		} else if _, ok := p.(*Retry); ok {
			t.Errorf("%s: llm.retries 0 disables retries", c.Provider)
		}
	}
	var log bytes.Buffer
	p, _ := New(config.LLM{Provider: "claude-code"})
	if r := WithRetryLog(p, &log).(*Retry); r.Log != &log || p.(*Retry).Log != nil {
		t.Error("WithRetryLog returns a copy logging to w")
	}
}

// A real 504 from an OpenAI-compatible gateway is retried end to end.
func TestOpenAICompatible504IsRetried(t *testing.T) {
	var mu sync.Mutex
	n := 0
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		mu.Lock()
		n++
		first := n == 1
		mu.Unlock()
		if first {
			http.Error(w, `{"error":{"type":"provider_timeout","message":"CLI request timed out"}}`, http.StatusGatewayTimeout)
			return
		}
		_, _ = w.Write([]byte(`{"model":"m","choices":[{"finish_reason":"stop","message":{"content":"{\"ok\":true}"}}]}`))
	}))
	defer srv.Close()
	r, waits, _ := retrying(&OpenAICompatible{BaseURL: srv.URL + "/v1", Model: "m"})
	resp, err := r.Complete(context.Background(), Request{Schema: json.RawMessage(testSchema)})
	if err != nil || string(resp.JSON) != `{"ok":true}` || n != 2 || len(*waits) != 1 {
		t.Fatalf("504 then success: n %d waits %v err %v", n, *waits, err)
	}
}

// fakeClaude writes a stand-in for the claude CLI that checks it runs non-interactively (stdin
// is not a terminal, -p and JSON output), echoes the prompt back and records its arguments.
func fakeClaude(t *testing.T) string {
	t.Helper()
	dir := t.TempDir()
	bin := filepath.Join(dir, "claude")
	script := `#!/bin/sh
[ -t 0 ] && { echo "stdin is a TTY" >&2; exit 3; }
[ "$1" = "-p" ] || { echo "not print mode" >&2; exit 4; }
printf '%s\n' "$@" > "` + dir + `/args.$$"
prompt=$(cat)
printf '{"is_error":false,"subtype":"success","result":"","structured_output":{"ok":true,"prompt":"%s"},"usage":{"input_tokens":5,"output_tokens":2}}' "$prompt"
`
	if err := os.WriteFile(bin, []byte(script), 0o700); err != nil { // #nosec G306 -- test helper must be executable
		t.Fatal(err)
	}
	return bin
}

func TestClaudeCodeNonInteractiveAndConcurrent(t *testing.T) {
	bin := fakeClaude(t)
	c := &ClaudeCode{Binary: bin, Effort: "medium", Timeout: 30 * time.Second}
	var wg sync.WaitGroup
	errs := make(chan error, 8)
	for i := 0; i < 8; i++ {
		wg.Add(1)
		go func(i int) {
			defer wg.Done()
			want := fmt.Sprintf("p%d", i)
			resp, err := c.Complete(context.Background(), Request{System: "s", Prompt: want, Schema: json.RawMessage(testSchema)})
			if err != nil {
				errs <- err
				return
			}
			var out struct{ Prompt string }
			if err := json.Unmarshal(resp.JSON, &out); err != nil || out.Prompt != want || resp.Model != DefaultClaudeModel {
				errs <- fmt.Errorf("call %d got %s (model %s)", i, resp.JSON, resp.Model)
			}
		}(i)
	}
	wg.Wait()
	close(errs)
	for err := range errs {
		t.Error(err)
	}
	files, _ := filepath.Glob(filepath.Join(filepath.Dir(bin), "args.*"))
	if len(files) != 8 {
		t.Fatalf("want 8 separate CLI processes, got %d", len(files))
	}
	raw, _ := os.ReadFile(files[0])
	args := string(raw)
	for _, want := range []string{"-p\n", "--output-format\njson\n", "--tools\n\n", "--no-session-persistence\n",
		"--model\n" + DefaultClaudeModel + "\n", "--effort\nmedium\n", "--json-schema\n"} {
		if !strings.Contains(args, want) {
			t.Errorf("CLI args missing %q:\n%s", want, args)
		}
	}
}

func TestClaudeCodeTimeoutIsRetryable(t *testing.T) {
	dir := t.TempDir()
	bin := filepath.Join(dir, "claude")
	if err := os.WriteFile(bin, []byte("#!/bin/sh\nsleep 5\n"), 0o700); err != nil { // #nosec G306 -- test helper
		t.Fatal(err)
	}
	c := &ClaudeCode{Binary: bin, Timeout: 100 * time.Millisecond}
	_, err := c.Complete(context.Background(), Request{Schema: json.RawMessage(testSchema)})
	if !errors.Is(err, execx.ErrTimeout) || !Retryable(err) {
		t.Fatalf("a per-call timeout must be an execx.ErrTimeout and retryable: %v", err)
	}
}
