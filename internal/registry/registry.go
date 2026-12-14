// Package registry grounds AI-written Terraform in live, versioned interfaces:
// Terraform Registry module interfaces (inputs, outputs, resources) and provider
// resource schemas. The agent works against what exists now, not training memory.
package registry

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/term"
)

// DefaultBaseURL is the public Terraform Registry.
const DefaultBaseURL = "https://registry.terraform.io"

// Client reads the Terraform Registry API with an on-disk cache keyed by exact version.
type Client struct {
	BaseURL  string
	HTTP     *http.Client
	CacheDir string // "" disables caching
}

func New(cacheDir string) *Client {
	return &Client{BaseURL: DefaultBaseURL, HTTP: newHTTPClient(), CacheDir: cacheDir}
}

// newHTTPClient returns the registry client: a 30 s timeout and no redirects (SEC-18).
func newHTTPClient() *http.Client {
	return &http.Client{Timeout: 30 * time.Second, CheckRedirect: func(*http.Request, []*http.Request) error {
		return errors.New("registry: redirect refused")
	}}
}

type Input struct {
	Name        string `json:"name"`
	Type        string `json:"type"`
	Description string `json:"description"`
	Default     string `json:"default"`
	Required    bool   `json:"required"`
}

type Output struct {
	Name        string `json:"name"`
	Description string `json:"description"`
}

type Resource struct {
	Name string `json:"name"`
	Type string `json:"type"`
}

type ProviderDep struct {
	Source  string `json:"source"`
	Version string `json:"version"`
}

// Module is one exact version of a registry module.
type Module struct {
	ID          string   `json:"id"`
	Namespace   string   `json:"namespace"`
	Name        string   `json:"name"`
	Provider    string   `json:"provider"`
	Version     string   `json:"version"`
	Versions    []string `json:"versions"`
	Source      string   `json:"source"`
	PublishedAt string   `json:"published_at"`
	Verified    bool     `json:"verified"`
	Deprecation any      `json:"deprecation"`
	Root        struct {
		Inputs       []Input       `json:"inputs"`
		Outputs      []Output      `json:"outputs"`
		Resources    []Resource    `json:"resources"`
		ProviderDeps []ProviderDep `json:"provider_dependencies"`
	} `json:"root"`
}

// Ref returns "<namespace>/<name>/<provider>".
func (m *Module) Ref() string { return m.Namespace + "/" + m.Name + "/" + m.Provider }

var refRx = regexp.MustCompile(`^([a-z0-9][a-z0-9_-]*)/([a-z0-9][a-z0-9_-]*)/([a-z0-9]+)$`)

// ParseRef validates "<namespace>/<name>/<provider>".
func ParseRef(ref string) (ns, name, provider string, err error) {
	m := refRx.FindStringSubmatch(strings.TrimSpace(ref))
	if m == nil {
		return "", "", "", fmt.Errorf("invalid registry module reference %q (want namespace/name/provider)", ref)
	}
	return m[1], m[2], m[3], nil
}

// Module returns the module at version ("" = latest). Exact versions are cached forever
// (a published registry version is immutable); "latest" is always fetched.
func (c *Client) Module(ctx context.Context, ref, version string) (*Module, error) {
	ns, name, prov, err := ParseRef(ref)
	if err != nil {
		return nil, err
	}
	if version != "" {
		if m, ok := c.cached(ns, name, prov, version); ok {
			return m, nil
		}
	}
	path := fmt.Sprintf("/v1/modules/%s/%s/%s", ns, name, prov)
	if version != "" {
		path += "/" + version
	}
	var m Module
	if err := c.get(ctx, path, &m); err != nil {
		return nil, err
	}
	if m.Version == "" {
		return nil, fmt.Errorf("registry: %s has no version information", ref)
	}
	c.store(&m)
	return &m, nil
}

// LatestProvider returns the latest version of a provider, e.g. ("hashicorp", "aws").
func (c *Client) LatestProvider(ctx context.Context, ns, name string) (string, error) {
	var out struct {
		Version string `json:"version"`
	}
	if err := c.get(ctx, fmt.Sprintf("/v1/providers/%s/%s", ns, name), &out); err != nil {
		return "", err
	}
	return out.Version, nil
}

func (c *Client) get(ctx context.Context, path string, v any) error {
	base := c.BaseURL
	if base == "" {
		base = DefaultBaseURL
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, strings.TrimRight(base, "/")+path, nil)
	if err != nil {
		return err
	}
	req.Header.Set("Accept", "application/json")
	hc := c.HTTP
	if hc == nil {
		hc = newHTTPClient()
	}
	resp, err := hc.Do(req)
	if err != nil {
		return fmt.Errorf("registry: %w", err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(io.LimitReader(resp.Body, 16<<20))
	if resp.StatusCode == http.StatusNotFound {
		return fmt.Errorf("registry: %s not found", path)
	}
	if resp.StatusCode/100 != 2 {
		return fmt.Errorf("registry: %s: HTTP %d", path, resp.StatusCode)
	}
	return json.Unmarshal(body, v)
}

func (c *Client) cachePath(ns, name, prov, version string) string {
	return filepath.Join(c.CacheDir, "modules", ns+"__"+name+"__"+prov+"__"+version+".json")
}

func (c *Client) cached(ns, name, prov, version string) (*Module, bool) {
	if c.CacheDir == "" {
		return nil, false
	}
	b, err := os.ReadFile(c.cachePath(ns, name, prov, version))
	if err != nil {
		return nil, false
	}
	var m Module
	if json.Unmarshal(b, &m) != nil {
		return nil, false
	}
	return &m, true
}

func (c *Client) store(m *Module) {
	if c.CacheDir == "" {
		return
	}
	p := c.cachePath(m.Namespace, m.Name, m.Provider, m.Version)
	if os.MkdirAll(filepath.Dir(p), 0o700) != nil {
		return
	}
	b, _ := json.Marshal(m)
	_ = os.WriteFile(p, b, 0o600)
}

// Describe renders the module's exact interface for a prompt.
func (m *Module) Describe() string {
	var b strings.Builder
	fmt.Fprintf(&b, "## Registry module %s (version %s)\n\n", m.Ref(), m.Version)
	fmt.Fprintf(&b, "Use exactly:\n```hcl\nsource  = %q\nversion = %q\n```\n", m.Ref(), m.Version)
	if m.Deprecation != nil {
		b.WriteString("WARNING: this module is marked deprecated in the registry.\n")
	}
	if len(m.Root.ProviderDeps) > 0 {
		b.WriteString("\nProvider requirements: ")
		for i, d := range m.Root.ProviderDeps {
			if i > 0 {
				b.WriteString(", ")
			}
			fmt.Fprintf(&b, "%s %s", d.Source, d.Version)
		}
		b.WriteString("\n")
	}
	ins := append([]Input(nil), m.Root.Inputs...)
	sort.Slice(ins, func(i, j int) bool {
		if ins[i].Required != ins[j].Required {
			return ins[i].Required
		}
		return ins[i].Name < ins[j].Name
	})
	b.WriteString("\n### Inputs (required first)\n")
	for _, in := range ins {
		req := "optional"
		if in.Required {
			req = "REQUIRED"
		}
		def := ""
		if !in.Required && in.Default != "" {
			def = " default=" + term.Clip(oneLine(in.Default), 60, "…")
		}
		fmt.Fprintf(&b, "- `%s` (%s, %s)%s: %s\n", in.Name, oneLine(in.Type), req, def, term.Clip(oneLine(in.Description), 160, "…"))
	}
	b.WriteString("\n### Outputs\n")
	for _, o := range m.Root.Outputs {
		fmt.Fprintf(&b, "- `%s`: %s\n", o.Name, term.Clip(oneLine(o.Description), 120, "…"))
	}
	if len(m.Root.Resources) > 0 {
		types := map[string]bool{}
		for _, r := range m.Root.Resources {
			types[r.Type] = true
		}
		names := make([]string, 0, len(types))
		for t := range types {
			names = append(names, t)
		}
		sort.Strings(names)
		fmt.Fprintf(&b, "\nCreates resource types: %s\n", strings.Join(names, ", "))
	}
	return b.String()
}

// NewerVersions returns versions newer than current, newest first (semantic order).
func NewerVersions(all []string, current string) []string {
	var out []string
	for _, v := range all {
		if compareSemver(v, current) > 0 {
			out = append(out, v)
		}
	}
	sort.Slice(out, func(i, j int) bool { return compareSemver(out[i], out[j]) > 0 })
	return out
}

func compareSemver(a, b string) int {
	pa, pb := strings.Split(strings.TrimPrefix(a, "v"), "."), strings.Split(strings.TrimPrefix(b, "v"), ".")
	for i := 0; i < 3; i++ {
		var x, y int
		if i < len(pa) {
			_, _ = fmt.Sscanf(pa[i], "%d", &x) // a non-numeric part compares as 0
		}
		if i < len(pb) {
			_, _ = fmt.Sscanf(pb[i], "%d", &y)
		}
		if x != y {
			if x > y {
				return 1
			}
			return -1
		}
	}
	return 0
}

func oneLine(s string) string { return strings.Join(strings.Fields(s), " ") }
