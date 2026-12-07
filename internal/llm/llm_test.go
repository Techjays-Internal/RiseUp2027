package llm

import (
	"context"
	"encoding/json"
	"net"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
)

const testSchema = `{"type":"object","properties":{"ok":{"type":"boolean"}},"required":["ok"]}`

// fakeChat records the request body and answers with a fixed structured reply.
func fakeChat(t *testing.T, got *map[string]any) *httptest.Server {
	t.Helper()
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" {
			t.Errorf("path = %s", r.URL.Path)
		}
		if err := json.NewDecoder(r.Body).Decode(got); err != nil {
			t.Fatal(err)
		}
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"model":"claude-opus-5-5","choices":[{"finish_reason":"stop","message":{"content":"{\"ok\":true}"}}],"usage":{"prompt_tokens":10,"completion_tokens":3}}`))
	}))
}

func TestOpenAICompatibleSendsEffort(t *testing.T) {
	cases := []struct {
		name, configured, perCall, want string
	}{
		{"configured default", "medium", "", "medium"},
		{"per-call override wins", "medium", "high", "high"},
		{"none set", "", "", ""},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			var got map[string]any
			srv := fakeChat(t, &got)
			defer srv.Close()
			o := &OpenAICompatible{BaseURL: srv.URL + "/v1", Model: "claude-opus-5-5", Effort: tc.configured}
			resp, err := o.Complete(context.Background(), Request{System: "s", Prompt: "p", Schema: json.RawMessage(testSchema), Effort: tc.perCall})
			if err != nil {
				t.Fatal(err)
			}
			if string(resp.JSON) != `{"ok":true}` || resp.InputTokens != 10 || resp.OutputTokens != 3 {
				t.Fatalf("unexpected response: %+v %s", resp, resp.JSON)
			}
			e, present := got["reasoning_effort"]
			if tc.want == "" {
				if present {
					t.Fatalf("reasoning_effort sent when unset: %v", e)
				}
				return
			}
			if e != tc.want {
				t.Fatalf("reasoning_effort = %v, want %s", e, tc.want)
			}
		})
	}
}

func TestOpenAICompatibleGatewayDownHint(t *testing.T) {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	addr := l.Addr().String()
	l.Close() // nothing listens here now
	o := &OpenAICompatible{BaseURL: "http://" + addr + "/v1", Model: "claude"}
	_, err = o.Complete(context.Background(), Request{Schema: json.RawMessage(testSchema)})
	if err == nil || !strings.Contains(err.Error(), "subapi status") {
		t.Fatalf("want gateway-down hint, got %v", err)
	}
}

func TestOpenAICompatibleKeepsKeysOffPlainHTTP(t *testing.T) {
	t.Setenv("IP_TEST_KEY", "k")
	o := &OpenAICompatible{BaseURL: "http://gateway.example.com/v1", Model: "m", APIKeyEnv: "IP_TEST_KEY"}
	_, err := o.Complete(context.Background(), Request{Schema: json.RawMessage(testSchema)})
	if err == nil || !strings.Contains(err.Error(), "plain HTTP") {
		t.Fatalf("an API key must not go to a remote host over http: %v", err)
	}
	for raw, want := range map[string]bool{"https://api.example.com/v1": true, "http://127.0.0.1:8787/v1": true,
		"http://localhost:11434/v1": true, "http://[::1]:8787/v1": true, "http://10.0.0.5/v1": false, "http://example.com/v1": false} {
		u, _ := url.Parse(raw)
		if got := secureEndpoint(u); got != want {
			t.Errorf("secureEndpoint(%s) = %v, want %v", raw, got, want)
		}
	}
}
