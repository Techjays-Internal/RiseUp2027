package tf

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestErrorLineAndProviderCrash(t *testing.T) {
	out := "module.db.data.aws_region.current: Read complete after 0s\n\nError: Plugin did not respond\n\n  with module.kms.aws_kms_key.this"
	if got := errorLine(out); got != "Error: Plugin did not respond" {
		t.Fatalf("errorLine = %q", got)
	}
	if errorLine("all good") != "" {
		t.Fatal("expected no error line")
	}
	if !providerCrash.MatchString(out) || providerCrash.MatchString("Error: Invalid reference") {
		t.Fatal("providerCrash pattern wrong")
	}
}

// A provider crash makes Plan retry once with -parallelism=8 and report the real Error: line.
func TestPlanRetriesAfterProviderCrash(t *testing.T) {
	dir := t.TempDir()
	calls := filepath.Join(dir, "calls")
	bin := filepath.Join(dir, "terraform")
	script := "#!/bin/sh\necho \"$@\" >> " + calls + "\ncase \"$*\" in *parallelism=30*) echo 'Read complete'; echo 'Error: Plugin did not respond' >&2; exit 1;; esac\nexit 0\n"
	if err := os.WriteFile(bin, []byte(script), 0o755); err != nil {
		t.Fatal(err)
	}
	r := &Runner{Bin: bin, Dir: dir}
	if err := r.Plan(context.Background(), "p.tfplan", true); err != nil {
		t.Fatalf("plan after retry: %v", err)
	}
	b, _ := os.ReadFile(calls)
	lines := strings.Split(strings.TrimSpace(string(b)), "\n")
	if len(lines) != 2 || !strings.Contains(lines[1], "-parallelism=8") {
		t.Fatalf("calls = %q", lines)
	}

	// A non-crash error is not retried and carries its Error: line.
	script2 := "#!/bin/sh\necho x >> " + calls + "\necho 'Error: Invalid reference' >&2\nexit 1\n"
	_ = os.WriteFile(bin, []byte(script2), 0o755)
	_ = os.Remove(calls)
	err := r.Plan(context.Background(), "p.tfplan", false)
	if err == nil || !strings.Contains(err.Error(), "Error: Invalid reference") {
		t.Fatalf("err = %v", err)
	}
	b, _ = os.ReadFile(calls)
	if strings.Count(string(b), "x") != 1 {
		t.Fatalf("non-crash error retried: %q", b)
	}
}
