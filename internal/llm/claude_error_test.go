package llm

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

// failingClaude writes a stand-in `claude` CLI that prints out (a JSON result) and exits 1.
func failingClaude(t *testing.T, out string) string {
	t.Helper()
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "out.json"), []byte(out), 0o600); err != nil {
		t.Fatal(err)
	}
	bin := filepath.Join(dir, "claude")
	script := "#!/bin/sh\ncat >/dev/null\ncat '" + filepath.Join(dir, "out.json") + "'\nexit 1\n"
	if err := os.WriteFile(bin, []byte(script), 0o700); err != nil { // #nosec G306 -- test helper must be executable
		t.Fatal(err)
	}
	return bin
}

// A failed `claude -p` (here the org usage limit, as seen in the 12 Dec live drill) is reported in
// one line with the status and error kind; the raw JSON result (session ids, usage, credential
// expiry) stays out of the message that lands in result.json and handoff.md.
func TestClaudeCodeProviderErrorIsOneLine(t *testing.T) {
	raw := `{"type":"result","subtype":"success","is_error":true,"session_id":"5b81f29b-ee92","total_cost_usd":0,` +
		`"usage":{"input_tokens":0,"output_tokens":0},"terminal_reason":"api_error","api_error_status":429,` +
		`"api_error_type":"rate_limit_error","api_error":"usage_limit_reached",` +
		`"result":"You've hit your org's monthly spend limit\n· your 5-hour limit resets 2:40am",` +
		`"credential_expires_at":"2027-01-08T17:49:41.579Z"}`
	c := &ClaudeCode{Binary: failingClaude(t, raw), Timeout: 10 * time.Second}
	_, err := c.Complete(context.Background(), Request{System: "s", Prompt: "p", Schema: []byte(`{}`)})
	if err == nil {
		t.Fatal("want an error")
	}
	msg := err.Error()
	want := "claude-code: AI provider unavailable: HTTP 429 usage_limit_reached: You've hit your org's monthly spend limit · your 5-hour limit resets 2:40am"
	if msg != want {
		t.Errorf("error = %q\nwant    %q", msg, want)
	}
	for _, leak := range []string{"session_id", "credential_expires_at", "{", "\n"} {
		if strings.Contains(msg, leak) {
			t.Errorf("error leaks %q: %s", leak, msg)
		}
	}
	var he *HTTPError
	if !errors.As(err, &he) || he.Status != 429 {
		t.Errorf("want an *HTTPError 429 in the chain, got %v", he)
	}
	if !Retryable(err) {
		t.Error("a 429 stays retryable")
	}
}

// Without an API status the summary keeps the subtype and the (clipped, one-line) message.
func TestClaudeCodeErrorWithoutStatus(t *testing.T) {
	raw := `{"type":"result","subtype":"error_during_execution","is_error":true,"session_id":"x","result":"` +
		strings.Repeat("a", 300) + `"}`
	c := &ClaudeCode{Binary: failingClaude(t, raw), Timeout: 10 * time.Second}
	_, err := c.Complete(context.Background(), Request{System: "s", Prompt: "p", Schema: []byte(`{}`)})
	if err == nil {
		t.Fatal("want an error")
	}
	msg := err.Error()
	if !strings.HasPrefix(msg, "claude-code: error_during_execution: aaa") || strings.Contains(msg, "session_id") || len(msg) > 260 {
		t.Errorf("error = %q", msg)
	}
	var he *HTTPError
	if errors.As(err, &he) {
		t.Errorf("no HTTP status was reported, got %v", he)
	}
}
