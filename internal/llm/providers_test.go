package llm

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
	"time"
)

// SEC-18: the OpenAI-compatible provider never follows a redirect (the bearer token must not
// reach another scheme or host) and its default client has a timeout.
func TestOpenAICompatibleRefusesRedirects(t *testing.T) {
	var followed atomic.Int32
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		followed.Add(1)
		w.Write([]byte(`{"choices":[{"message":{"content":"{}"}}]}`))
	}))
	defer target.Close()
	redirector := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, target.URL+"/chat/completions", http.StatusTemporaryRedirect)
	}))
	defer redirector.Close()
	t.Setenv("TEST_LLM_KEY", "fixture-token")
	o := &OpenAICompatible{BaseURL: redirector.URL, Model: "m", APIKeyEnv: "TEST_LLM_KEY"}
	_, err := o.Complete(context.Background(), Request{Schema: []byte(`{"type":"object"}`)})
	if err == nil || !errors.Is(err, errRedirect) || followed.Load() != 0 {
		t.Fatalf("redirect must be refused: err=%v followed=%d", err, followed.Load())
	}
}

func TestNewHTTPClient(t *testing.T) {
	for _, c := range []struct{ in, want time.Duration }{{0, defaultHTTPTimeout}, {-1, defaultHTTPTimeout}, {time.Minute, time.Minute}} {
		hc := newHTTPClient(c.in)
		if hc.Timeout != c.want || hc.CheckRedirect == nil || hc == http.DefaultClient {
			t.Errorf("newHTTPClient(%v): timeout %v, redirect check %v", c.in, hc.Timeout, hc.CheckRedirect != nil)
		}
	}
}

// SEC-17: model-written text loses terminal control characters except newline and tab.
func TestPrintableText(t *testing.T) {
	cases := []struct{ in, want string }{
		{"plain text", "plain text"},
		{"line 1\nline 2\tcol", "line 1\nline 2\tcol"},
		{"\x1b[2J\x1b[Hroot cause", "[2J[Hroot cause"},
		{"title\x1b]0;pwned\x07", "title]0;pwned"},
		{"over\rwrite", "overwrite"},
		{"c1\u009b31mred\u0085", "c131mred"},
		{"del\x7f and nul\x00", "del and nul"},
		{"unicode ✓ — ok", "unicode ✓ — ok"},
	}
	for _, c := range cases {
		if got := PrintableText(c.in); got != c.want {
			t.Errorf("PrintableText(%q) = %q, want %q", c.in, got, c.want)
		}
		if strings.ContainsAny(PrintableText(c.in), "\x1b\x07\r\x00\u009b") {
			t.Errorf("control character left in %q", c.in)
		}
	}
}
