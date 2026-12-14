package tf

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"runtime"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/execx"
)

// Lock files written while reusing the shared provider cache
// (TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE) record only this machine's checksum, so
// `terraform init` on another platform (CI on Linux) fails with "the current package … doesn't
// match any of the checksums" (2026-12-06). EnsurePortableLock adds the registry checksums of every
// platform ("zh:") plus Linux and this platform's package hashes ("h1:"), computed once per provider
// version with `terraform providers lock` and cached under the plugin cache.

var (
	lockBlockRx   = regexp.MustCompile(`(?s)provider "([^"]+)" \{(.*?)\n\}`)
	lockVersionRx = regexp.MustCompile(`version\s*=\s*"([^"]+)"`)
	lockHashesRx  = regexp.MustCompile(`(?s)hashes = \[(.*?)\]`)
	lockQuotedRx  = regexp.MustCompile(`"([^"]+)"`)
)

// lockPlatforms are recorded in every lock file: CI (Linux) and this machine.
func lockPlatforms() []string {
	ps := []string{"linux_amd64", runtime.GOOS + "_" + runtime.GOARCH}
	if ps[1] == ps[0] {
		return ps[:1]
	}
	return ps
}

func hashCacheFile(provider, version string) string {
	name := strings.NewReplacer("/", "_", ":", "_").Replace(provider) + "@" + version + ".txt"
	return filepath.Join(PluginCacheDir(), ".infra-pilot-hashes", name)
}

// EnsurePortableLock adds missing cross-platform checksums to dir/.terraform.lock.hcl. It never
// removes a hash. Failures are returned so the caller can warn; the lock file stays as it was.
func (r *Runner) EnsurePortableLock(ctx context.Context) error {
	path := filepath.Join(r.Dir, ".terraform.lock.hcl")
	b, err := os.ReadFile(path) // #nosec G304 -- the deployment's own lock file
	if err != nil {
		return nil // no lock file (no providers yet)
	}
	text := string(b)
	changed := false
	var firstErr error
	out := lockBlockRx.ReplaceAllStringFunc(text, func(block string) string {
		m := lockBlockRx.FindStringSubmatch(block)
		provider, body := m[1], m[2]
		vm := lockVersionRx.FindStringSubmatch(body)
		hm := lockHashesRx.FindStringSubmatch(body)
		if vm == nil || hm == nil {
			return block
		}
		have := map[string]bool{}
		for _, q := range lockQuotedRx.FindAllStringSubmatch(hm[1], -1) {
			have[q[1]] = true
		}
		hasZH := false
		for h := range have {
			if strings.HasPrefix(h, "zh:") {
				hasZH = true
			}
		}
		if hasZH {
			return block
		}
		extra, err := r.providerHashes(ctx, provider, vm[1])
		if err != nil {
			if firstErr == nil {
				firstErr = err
			}
			return block
		}
		for _, h := range extra {
			have[h] = true
		}
		all := make([]string, 0, len(have))
		for h := range have {
			all = append(all, h)
		}
		sort.Strings(all)
		var nb strings.Builder
		nb.WriteString("hashes = [\n")
		for _, h := range all {
			fmt.Fprintf(&nb, "    %q,\n", h)
		}
		nb.WriteString("  ]")
		changed = true
		return `provider "` + provider + `" {` + strings.Replace(body, hm[0], nb.String(), 1) + "\n}"
	})
	if changed {
		if err := os.WriteFile(path, []byte(out), 0o644); err != nil { // #nosec G306 -- committed lock file, reviewed like code
			return err
		}
	}
	return firstErr
}

// providerHashes returns the cached checksums of provider@version, computing them once.
func (r *Runner) providerHashes(ctx context.Context, provider, version string) ([]string, error) {
	cache := hashCacheFile(provider, version)
	if b, err := os.ReadFile(cache); err == nil { // #nosec G304 -- infra-pilot's own cache file
		if hs := strings.Fields(string(b)); len(hs) > 0 {
			return hs, nil
		}
	}
	parts := strings.Split(provider, "/") // registry.terraform.io/hashicorp/aws
	if len(parts) != 3 {
		return nil, fmt.Errorf("unexpected provider address %q", provider)
	}
	dir, err := os.MkdirTemp("", "infra-pilot-lock-")
	if err != nil {
		return nil, err
	}
	defer func() { _ = os.RemoveAll(dir) }()
	src := fmt.Sprintf("terraform {\n  required_providers {\n    p = { source = %q, version = %q }\n  }\n}\n", parts[1]+"/"+parts[2], version)
	if err := os.WriteFile(filepath.Join(dir, "main.tf"), []byte(src), 0o600); err != nil {
		return nil, err
	}
	args := []string{"providers", "lock"}
	for _, p := range lockPlatforms() {
		args = append(args, "-platform="+p)
	}
	env := []string{}
	for _, e := range r.Env { // the lock command downloads packages itself; no shared cache writes
		if !strings.HasPrefix(e, "TF_PLUGIN_CACHE_DIR=") {
			env = append(env, e)
		}
	}
	res, err := execx.Run(ctx, execx.Cmd{Name: r.Bin, Args: append(args, "-no-color"), Dir: dir, Env: append(env, "TF_IN_AUTOMATION=1", "TF_PLUGIN_CACHE_DIR="), Timeout: 15 * time.Minute})
	if err != nil {
		return nil, fmt.Errorf("terraform providers lock %s %s: %w (%s)", provider, version, err, execx.Tail(res.Stderr, 5))
	}
	lb, err := os.ReadFile(filepath.Join(dir, ".terraform.lock.hcl")) // #nosec G304 -- temp dir we created
	if err != nil {
		return nil, err
	}
	var hs []string
	if m := lockHashesRx.FindStringSubmatch(string(lb)); m != nil {
		for _, q := range lockQuotedRx.FindAllStringSubmatch(m[1], -1) {
			hs = append(hs, q[1])
		}
	}
	if len(hs) == 0 {
		return nil, fmt.Errorf("no hashes recorded for %s %s", provider, version)
	}
	if err := os.MkdirAll(filepath.Dir(cache), 0o755); err == nil {
		_ = os.WriteFile(cache, []byte(strings.Join(hs, "\n")+"\n"), 0o644) // #nosec G306 -- public checksums
	}
	return hs, nil
}
