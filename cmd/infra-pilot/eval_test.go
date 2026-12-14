package main

import (
	"io"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestLoadTriageFixturesDefaultAndFlag(t *testing.T) {
	root := filepath.Join("..", "..")
	def, err := loadTriageFixtures(root, "")
	if err != nil || len(def) < 20 {
		t.Fatalf("default fixtures: %d, %v", len(def), err)
	}
	// Relative to the repository root (the working directory here is cmd/infra-pilot).
	held, err := loadTriageFixtures(root, "evals/triage-heldout")
	if err != nil || len(held) != 5 {
		t.Fatalf("held-out fixtures: %d, %v", len(held), err)
	}
	if !strings.HasPrefix(held[0].Name, "heldout-") {
		t.Fatalf("--fixtures must load the given directory, got %s", held[0].Name)
	}
	// Relative to the working directory, and absolute.
	if fx, err := loadTriageFixtures("/nonexistent", "../../evals/triage-heldout"); err != nil || len(fx) != 5 {
		t.Fatalf("cwd-relative: %d, %v", len(fx), err)
	}
	abs, _ := filepath.Abs(filepath.Join(root, "evals", "triage-heldout"))
	if fx, err := loadTriageFixtures("/nonexistent", abs); err != nil || len(fx) != 5 {
		t.Fatalf("absolute: %d, %v", len(fx), err)
	}
	// The second held-out set loads the same way.
	held2, err := loadTriageFixtures(root, "evals/triage-heldout-2")
	if err != nil || len(held2) != 15 || !strings.HasPrefix(held2[0].Name, "h2-") {
		t.Fatalf("held-out-2 fixtures: %d, %v", len(held2), err)
	}
	// A missing or empty directory is an error, not a silent empty suite.
	if _, err := loadTriageFixtures(root, "evals/no-such-dir"); err == nil {
		t.Fatal("missing --fixtures dir must fail")
	}
	empty := t.TempDir()
	if _, err := loadTriageFixtures(root, empty); err == nil || !strings.Contains(err.Error(), "no *.yaml") {
		t.Fatalf("empty --fixtures dir must fail: %v", err)
	}
	// A broken fixture fails strictly, as in the default suite.
	bad := t.TempDir()
	if err := os.WriteFile(filepath.Join(bad, "x.yaml"), []byte("name: x\nbogus: 1\n"), 0o600); err != nil {
		t.Fatal(err)
	}
	if _, err := loadTriageFixtures(root, bad); err == nil {
		t.Fatal("unknown fixture field must fail")
	}
}

func TestEvalFixturesNeedsTriageSuite(t *testing.T) {
	for _, args := range [][]string{
		{"--fixtures", "evals/triage-heldout"},
		{"--suite", "cases", "--fixtures", "evals/triage-heldout"},
	} {
		c := evalCmd(&opts{})
		c.SetArgs(args)
		c.SetOut(io.Discard)
		c.SetErr(io.Discard)
		if err := c.Execute(); err == nil || !strings.Contains(err.Error(), "--suite triage") {
			t.Fatalf("%v: want a --suite triage error, got %v", args, err)
		}
	}
}

func TestSwapDirName(t *testing.T) {
	now := time.Date(2026, 12, 12, 9, 0, 0, 0, time.UTC)
	if got := swapDirName("", now); got != "triage-swap-20261212" {
		t.Fatal(got)
	}
	if got := swapDirName("evals/triage-heldout/", now); got != "triage-heldout-swap-20261212" {
		t.Fatal(got)
	}
	if got := swapDirName("evals/triage-heldout-2", now); got != "triage-heldout-2-swap-20261212" {
		t.Fatal(got)
	}
}
