package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/spec"
)

func TestAppNameFromDir(t *testing.T) {
	for in, want := range map[string]string{
		"bos-v1.5": "bos-v1-5", "My_App": "my-app", "irona": "irona", "static-site": "static-site",
		"..odd..name..": "odd-name", "a  b": "a-b",
	} {
		if got := appNameFromDir(in); got != want {
			t.Errorf("appNameFromDir(%q) = %q, want %q", in, got, want)
		}
	}
}

// SEC-14: --app (and the positional app name) must follow the deploy spec's DNS-name rule, so a
// name like ../../x never becomes a path outside deployments/ or .infra-pilot/runs/.
func TestResolveAppValidatesTheName(t *testing.T) {
	for _, bad := range []string{"../../x", "a/b", "Shop", "-shop", "shop-", "1shop", "s", "shop_app", strings.Repeat("a", 41)} {
		o := &opts{app: bad}
		if err := o.resolveApp(); err == nil || !strings.Contains(err.Error(), "invalid app name") {
			t.Errorf("app %q: want an invalid-name error, got %v", bad, err)
		}
	}
	for _, good := range []string{"shop", "llm-gateway-demo", "bos-v1-5", "ab", strings.Repeat("a", 40)} {
		o := &opts{app: good}
		if err := o.resolveApp(); err != nil || o.app != good {
			t.Errorf("app %q rejected: %v", good, err)
		}
	}
	// The spec applies the same rule (internal/spec dnsName).
	for _, name := range []string{"shop", "../../x", "Shop", "s"} {
		s := &spec.Spec{APIVersion: spec.APIVersion, App: name}
		specOK := !strings.Contains(fmt.Sprint(s.Validate()), "must be lowercase letters, digits and hyphens")
		if specOK != (validAppName(name) == nil) {
			t.Errorf("app %q: CLI and spec rules differ", name)
		}
	}
}

// SEC-15: the run log of a command is owner-only, also when an older 0644 last.log is reused.
func TestLastLogIsOwnerOnly(t *testing.T) {
	root := project(t)
	log := filepath.Join(root, ".infra-pilot", "runs", "shop", "last.log")
	if err := os.WriteFile(log, []byte("old"), 0o644); err != nil {
		t.Fatal(err)
	}
	runShow(t, root, "--section", "summary")
	st, err := os.Stat(log)
	if err != nil || st.Mode().Perm() != 0o600 {
		t.Fatalf("last.log: %v %v", st, err)
	}
}
