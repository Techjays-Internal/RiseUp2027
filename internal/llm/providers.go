package llm

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"sort"
	"strings"
	"syscall"
	"time"
	"unicode"

	"github.com/anthropics/anthropic-sdk-go/v2"
	"github.com/anthropics/anthropic-sdk-go/v2/option"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/term"
)

// Anthropic calls the Claude API through the official Go SDK, using structured
// outputs (output_config.format) and adaptive thinking with a configurable effort.
// Server-side refusal fallbacks are enabled ("default" routing).
type Anthropic struct {
	client  anthropic.Client
	model   string
	effort  string
	timeout time.Duration
}

func NewAnthropic(c config.LLM) (*Anthropic, error) {
	keyEnv := c.APIKeyEnv
	if keyEnv == "" {
		keyEnv = "ANTHROPIC_API_KEY"
	}
	// One retry layer for every provider (retry.go): the SDK's own retries are switched off.
	opts := []option.RequestOption{option.WithMaxRetries(0)}
	if k := os.Getenv(keyEnv); k != "" {
		opts = append(opts, option.WithAPIKey(k))
	} // otherwise the SDK resolves credentials itself (e.g. `ant auth login` profile)
	model := c.Model
	if model == "" {
		model = DefaultClaudeModel
	}
	return &Anthropic{client: anthropic.NewClient(opts...), model: model, effort: c.Effort, timeout: c.Timeout}, nil
}

func (a *Anthropic) Name() string { return "anthropic" }

func (a *Anthropic) Complete(ctx context.Context, r Request) (*Response, error) {
	if a.timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, a.timeout)
		defer cancel()
	}
	var schema map[string]any
	if err := json.Unmarshal(r.Schema, &schema); err != nil {
		return nil, fmt.Errorf("anthropic: invalid schema: %w: %w", ErrBadOutput, err)
	}
	maxTokens := int64(r.MaxTokens)
	if maxTokens == 0 {
		maxTokens = 32000
	}
	start := time.Now()
	stream := a.client.Beta.Messages.NewStreaming(ctx, anthropic.BetaMessageNewParams{
		Model:     anthropic.Model(a.model),
		MaxTokens: maxTokens,
		System:    []anthropic.BetaTextBlockParam{{Text: r.System}},
		Messages: []anthropic.BetaMessageParam{
			anthropic.NewBetaUserMessage(anthropic.NewBetaTextBlock(r.Prompt)),
		},
		OutputConfig: anthropic.BetaOutputConfigParam{
			Effort: anthropic.BetaOutputConfigEffort(effortOr(r.Effort, a.effort)),
			Format: anthropic.BetaJSONOutputFormatParam{Schema: schema},
		},
		Fallbacks: anthropic.BetaFallbacksParamOfDefault(),
		Betas:     []anthropic.AnthropicBeta{"server-side-fallback-2026-07-01"},
	})
	msg := anthropic.BetaMessage{}
	for stream.Next() {
		if err := msg.Accumulate(stream.Current()); err != nil {
			return nil, fmt.Errorf("anthropic: %w", err)
		}
	}
	if err := stream.Err(); err != nil {
		var apierr *anthropic.Error
		if errors.As(err, &apierr) {
			return nil, fmt.Errorf("anthropic: %w: %w", &HTTPError{Provider: "anthropic", Status: apierr.StatusCode, Body: term.Clip(err.Error(), 400, "...")}, err)
		}
		return nil, fmt.Errorf("anthropic: %w", err)
	}
	switch msg.StopReason {
	case anthropic.BetaStopReasonRefusal:
		return nil, fmt.Errorf("anthropic: request refused by the model: %w", ErrBadOutput)
	case anthropic.BetaStopReasonMaxTokens:
		return nil, fmt.Errorf("anthropic: response truncated at max_tokens=%d: %w", maxTokens, ErrBadOutput)
	}
	var text string
	for _, b := range msg.Content {
		if t, ok := b.AsAny().(anthropic.BetaTextBlock); ok {
			text += t.Text
		}
	}
	if !json.Valid([]byte(text)) {
		return nil, fmt.Errorf("anthropic: response is not valid JSON: %w", ErrBadOutput)
	}
	return &Response{
		JSON:         json.RawMessage(text),
		Provider:     a.Name(),
		Model:        string(msg.Model),
		InputTokens:  int(msg.Usage.InputTokens + msg.Usage.CacheCreationInputTokens + msg.Usage.CacheReadInputTokens),
		OutputTokens: int(msg.Usage.OutputTokens),
		Duration:     time.Since(start),
	}, nil
}

func effortOr(override, def string) string {
	if override != "" {
		return override
	}
	return def
}

// ClaudeCode calls the Claude Code CLI in headless mode on the user's existing
// subscription. It runs with NO tools (--tools ""), no MCP servers, no session
// persistence, a replacement system prompt, and from an empty temporary working
// directory so no project files or settings are loaded.
//
// It is non-interactive: -p (print mode) reads the prompt from stdin (a pipe, never a TTY) and
// writes one JSON result to stdout. Each call runs its own process in its own temporary directory
// with a hard per-call timeout (execx kills the whole process group), and the struct is read-only
// after construction, so concurrent calls are safe.
type ClaudeCode struct {
	Model   string
	Effort  string
	Timeout time.Duration
	Binary  string // default "claude"
}

func (c *ClaudeCode) Name() string { return "claude-code" }

type claudeResult struct {
	IsError          bool            `json:"is_error"`
	Subtype          string          `json:"subtype"`
	Result           string          `json:"result"`
	APIErrorStatus   int             `json:"api_error_status"`
	APIError         string          `json:"api_error"`
	StructuredOutput json.RawMessage `json:"structured_output"`
	TotalCostUSD     float64         `json:"total_cost_usd"`
	Usage            struct {
		InputTokens         int `json:"input_tokens"`
		OutputTokens        int `json:"output_tokens"`
		CacheCreationTokens int `json:"cache_creation_input_tokens"`
		CacheReadTokens     int `json:"cache_read_input_tokens"`
	} `json:"usage"`
}

func (c *ClaudeCode) Complete(ctx context.Context, r Request) (*Response, error) {
	bin := c.Binary
	if bin == "" {
		bin = "claude"
	}
	model := c.Model
	if model == "" {
		model = DefaultClaudeModel
	}
	dir, err := os.MkdirTemp("", "infra-pilot-llm-")
	if err != nil {
		return nil, err
	}
	defer os.RemoveAll(dir)

	args := []string{"-p",
		"--output-format", "json",
		"--tools", "",
		"--strict-mcp-config",
		"--no-session-persistence",
		"--model", model,
		"--system-prompt", r.System,
		"--json-schema", string(r.Schema),
	}
	effort := c.Effort
	if r.Effort != "" {
		effort = r.Effort
	}
	if effort != "" {
		args = append(args, "--effort", effort)
	}
	res, err := execx.Run(ctx, execx.Cmd{Name: bin, Args: args, Dir: dir, Stdin: strings.NewReader(r.Prompt), Timeout: c.Timeout})
	var out claudeResult
	if err != nil {
		// A failed run still prints its JSON result (e.g. "API Error: 529 overloaded"): report that,
		// keeping err wrapped so timeouts stay recognisable to the retry layer.
		if json.Unmarshal([]byte(res.Stdout), &out) == nil && out.IsError && (out.Result != "" || out.APIErrorStatus != 0) {
			return nil, out.failure(err)
		}
		return nil, fmt.Errorf("claude-code: %w", err)
	}
	if err := json.Unmarshal([]byte(res.Stdout), &out); err != nil {
		return nil, fmt.Errorf("claude-code: unexpected output: %w: %v: %s", ErrBadOutput, err, execx.Tail(res.Stdout, 5))
	}
	if out.IsError || out.Subtype != "success" {
		return nil, fmt.Errorf("claude-code: %s: %s", out.Subtype, execx.Tail(out.Result, 5))
	}
	if len(out.StructuredOutput) == 0 || string(out.StructuredOutput) == "null" {
		return nil, fmt.Errorf("claude-code: no structured output returned: %w", ErrBadOutput)
	}
	return &Response{
		JSON:         out.StructuredOutput,
		Provider:     c.Name(),
		Model:        model,
		InputTokens:  out.Usage.InputTokens + out.Usage.CacheCreationTokens + out.Usage.CacheReadTokens,
		OutputTokens: out.Usage.OutputTokens,
		CostUSD:      out.TotalCostUSD, // notional on a subscription; recorded for comparison
		Duration:     res.Duration,
	}, nil
}

// claudeError is a failed `claude -p` run summarised to one line. The CLI's full JSON result
// (session ids, usage counters, credential expiry) never reaches error messages, which end up in
// the terminal, result.json and handoff.md. It still unwraps to the run's error (timeouts stay
// recognisable) and, when the CLI reports one, to an *HTTPError with the API status (429/5xx are
// retried like any other provider's).
type claudeError struct {
	summary string
	errs    []error
}

func (e *claudeError) Error() string   { return e.summary }
func (e *claudeError) Unwrap() []error { return e.errs }

// oneLine collapses whitespace and clips s to n bytes.
func oneLine(s string, n int) string {
	return term.Clip(strings.Join(strings.Fields(s), " "), n, "...")
}

// failure summarises a failed run: "claude-code: AI provider unavailable: HTTP 429
// usage_limit_reached: <message>" when the API answered with an error status, else
// "claude-code: <subtype>: <message>".
func (r claudeResult) failure(runErr error) error {
	msg := oneLine(r.Result, 200)
	e := &claudeError{errs: []error{runErr}}
	if r.APIErrorStatus != 0 {
		kind := r.APIError
		if kind == "" {
			kind = "api_error"
		}
		e.summary = fmt.Sprintf("claude-code: AI provider unavailable: HTTP %d %s", r.APIErrorStatus, kind)
		if msg != "" {
			e.summary += ": " + msg
		}
		e.errs = append(e.errs, &HTTPError{Provider: "claude-code", Status: r.APIErrorStatus, Body: kind})
		return e
	}
	e.summary = fmt.Sprintf("claude-code: %s: %s", r.Subtype, msg)
	return e
}

// OpenAICompatible calls any endpoint implementing the OpenAI Chat Completions API
// with JSON-schema response formats: e.g. Google Gemini's OpenAI-compatible endpoint,
// Ollama or vLLM (self-hosted models in Week 2).
type OpenAICompatible struct {
	BaseURL   string
	Model     string
	APIKeyEnv string
	Effort    string // optional default reasoning_effort (low | medium | high | xhigh | max)
	Timeout   time.Duration
	Client    *http.Client
}

func (o *OpenAICompatible) Name() string { return "openai-compatible" }

func (o *OpenAICompatible) Complete(ctx context.Context, r Request) (*Response, error) {
	var schema any
	if err := json.Unmarshal(r.Schema, &schema); err != nil {
		return nil, fmt.Errorf("openai-compatible: invalid schema: %w: %w", ErrBadOutput, err)
	}
	payload := map[string]any{
		"model": o.Model,
		"messages": []map[string]string{
			{"role": "system", "content": r.System},
			{"role": "user", "content": r.Prompt},
		},
		"response_format": map[string]any{
			"type":        "json_schema",
			"json_schema": map[string]any{"name": "result", "schema": strictSchema(schema), "strict": true},
		},
	}
	// Thinking effort: the per-call override wins over the configured default.
	// Sent as the standard reasoning_effort field (SubAPI maps it to Claude's --effort).
	effort := o.Effort
	if r.Effort != "" {
		effort = r.Effort
	}
	if effort != "" {
		payload["reasoning_effort"] = effort
	}
	body, _ := json.Marshal(payload)
	if o.Timeout > 0 {
		var cancel context.CancelFunc
		ctx, cancel = context.WithTimeout(ctx, o.Timeout)
		defer cancel()
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, strings.TrimRight(o.BaseURL, "/")+"/chat/completions", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	if o.APIKeyEnv != "" {
		key := os.Getenv(o.APIKeyEnv)
		if key == "" {
			return nil, fmt.Errorf("openai-compatible: environment variable %s is not set", o.APIKeyEnv)
		}
		if !secureEndpoint(req.URL) {
			return nil, fmt.Errorf("openai-compatible: refusing to send the API key in %s over plain HTTP to %s; use https (plain http is allowed only for localhost)", o.APIKeyEnv, req.URL.Host)
		}
		req.Header.Set("Authorization", "Bearer "+key)
	}
	client := o.Client
	if client == nil {
		client = newHTTPClient(o.Timeout)
	}
	start := time.Now()
	resp, err := client.Do(req)
	if err != nil {
		if errors.Is(err, syscall.ECONNREFUSED) {
			return nil, fmt.Errorf("openai-compatible: nothing is listening at %s (is the SubAPI gateway running? check with: subapi status): %w", o.BaseURL, err)
		}
		return nil, fmt.Errorf("openai-compatible: %w", err)
	}
	defer resp.Body.Close()
	raw, _ := io.ReadAll(io.LimitReader(resp.Body, 32<<20))
	if resp.StatusCode/100 != 2 {
		return nil, &HTTPError{Provider: o.Name(), Status: resp.StatusCode, Body: term.Clip(string(raw), 400, "...")}
	}
	var out struct {
		Model   string `json:"model"`
		Choices []struct {
			FinishReason string `json:"finish_reason"`
			Message      struct {
				Content string `json:"content"`
			} `json:"message"`
		} `json:"choices"`
		Usage struct {
			PromptTokens     int `json:"prompt_tokens"`
			CompletionTokens int `json:"completion_tokens"`
		} `json:"usage"`
	}
	if err := json.Unmarshal(raw, &out); err != nil {
		return nil, fmt.Errorf("openai-compatible: unexpected response: %w: %w", ErrBadOutput, err)
	}
	if len(out.Choices) == 0 {
		return nil, fmt.Errorf("openai-compatible: no choices returned")
	}
	if out.Choices[0].FinishReason == "length" {
		return nil, fmt.Errorf("openai-compatible: response truncated: %w", ErrBadOutput)
	}
	content := strings.TrimSpace(out.Choices[0].Message.Content)
	var parsed any
	if err := json.Unmarshal([]byte(content), &parsed); err != nil {
		return nil, fmt.Errorf("openai-compatible: response is not valid JSON: %w", ErrBadOutput)
	}
	// The strict schema made optional fields required-but-nullable; a null means "not given".
	if b, err := json.Marshal(dropNulls(parsed)); err == nil {
		content = string(b)
	}
	return &Response{JSON: json.RawMessage(content), Provider: o.Name(), Model: out.Model,
		InputTokens: out.Usage.PromptTokens, OutputTokens: out.Usage.CompletionTokens, Duration: time.Since(start)}, nil
}

// defaultHTTPTimeout bounds a request when no timeout is configured (the config default).
const defaultHTTPTimeout = 15 * time.Minute

// errRedirect is returned for any redirect: following one could send the bearer token to
// another scheme or host (an https -> http redirect on the same host keeps the header).
var errRedirect = errors.New("redirect refused: configure the final URL of the endpoint as base_url")

// newHTTPClient returns the client of an OpenAI-compatible call: a timeout (the request's own, or
// defaultHTTPTimeout) and no redirects (SEC-18; http.DefaultClient has neither).
func newHTTPClient(timeout time.Duration) *http.Client {
	if timeout <= 0 {
		timeout = defaultHTTPTimeout
	}
	return &http.Client{Timeout: timeout, CheckRedirect: func(*http.Request, []*http.Request) error { return errRedirect }}
}

// PrintableText removes C0 and C1 control characters (ESC, CSI, BEL, CR, DEL, ...) except newline
// and tab from model-written text (root cause, steps, summaries) before it is printed to a
// terminal, so the text cannot move the cursor, rewrite earlier lines or change the title (SEC-17).
func PrintableText(s string) string {
	return strings.Map(func(r rune) rune {
		if r == '\n' || r == '\t' {
			return r
		}
		if unicode.IsControl(r) {
			return -1
		}
		return r
	}, s)
}

// secureEndpoint reports whether credentials may be sent to u: https anywhere, plain http only to
// the local machine (the SubAPI gateway on 127.0.0.1, a local Ollama).
func secureEndpoint(u *url.URL) bool {
	if u.Scheme == "https" {
		return true
	}
	h := u.Hostname()
	if h == "localhost" {
		return true
	}
	ip := net.ParseIP(h)
	return u.Scheme == "http" && ip != nil && ip.IsLoopback()
}

// strictSchema returns a copy of the schema in the form OpenAI-style strict structured outputs
// accept (and that the Codex CLI behind the SubAPI gateway requires): every object lists all of its
// properties as required and forbids others; a property that was optional becomes nullable, and
// dropNulls removes its null from the answer, so the caller sees the same shape as before. The
// caller validates and normalises the answer either way.
func strictSchema(schema any) any {
	m, ok := schema.(map[string]any)
	if !ok {
		return schema
	}
	out := make(map[string]any, len(m))
	for k, v := range m {
		out[k] = v
	}
	if props, ok := m["properties"].(map[string]any); ok {
		req := map[string]bool{}
		if rs, ok := m["required"].([]any); ok {
			for _, r := range rs {
				if s, ok := r.(string); ok {
					req[s] = true
				}
			}
		}
		names := make([]string, 0, len(props))
		np := make(map[string]any, len(props))
		for name, sub := range props {
			names = append(names, name)
			ss := strictSchema(sub)
			if !req[name] {
				ss = nullable(ss)
			}
			np[name] = ss
		}
		sort.Strings(names)
		all := make([]any, len(names))
		for i, n := range names {
			all[i] = n
		}
		out["properties"], out["required"] = np, all
		if _, set := m["additionalProperties"]; !set {
			out["additionalProperties"] = false
		}
	}
	if items, ok := m["items"]; ok {
		out["items"] = strictSchema(items)
	}
	return out
}

// nullable lets a schema also accept null: a "type" gains "null"; a schema without a type (an
// enum, a $ref) is wrapped in anyOf with {"type": "null"}.
func nullable(schema any) any {
	m, ok := schema.(map[string]any)
	if !ok {
		return schema
	}
	out := make(map[string]any, len(m)+1)
	for k, v := range m {
		out[k] = v
	}
	switch t := m["type"].(type) {
	case string:
		out["type"] = []any{t, "null"}
	case []any:
		for _, x := range t {
			if x == "null" {
				return out
			}
		}
		out["type"] = append(append([]any{}, t...), "null")
	default:
		return map[string]any{"anyOf": []any{schema, map[string]any{"type": "null"}}}
	}
	if e, ok := m["enum"].([]any); ok {
		out["enum"] = append(append([]any{}, e...), nil)
	}
	return out
}

// dropNulls removes object fields whose value is null, recursively.
func dropNulls(v any) any {
	switch x := v.(type) {
	case map[string]any:
		for k, e := range x {
			if e == nil {
				delete(x, k)
				continue
			}
			x[k] = dropNulls(e)
		}
	case []any:
		for i, e := range x {
			x[i] = dropNulls(e)
		}
	}
	return v
}

// allRequired reports whether every object in the schema requires all of its properties (the
// form strictSchema produces).
func allRequired(schema any) bool {
	m, ok := schema.(map[string]any)
	if !ok {
		return true
	}
	if props, ok := m["properties"].(map[string]any); ok {
		req := map[string]bool{}
		if rs, ok := m["required"].([]any); ok {
			for _, r := range rs {
				if s, ok := r.(string); ok {
					req[s] = true
				}
			}
		}
		for name, sub := range props {
			if !req[name] || !allRequired(sub) {
				return false
			}
		}
	}
	if items, ok := m["items"]; ok && !allRequired(items) {
		return false
	}
	return true
}
