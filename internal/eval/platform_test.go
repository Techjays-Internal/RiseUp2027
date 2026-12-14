package eval

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestJudgeCurrentPlatform(t *testing.T) {
	c := voting
	c.CurrentPlatform = "kubernetes"
	r := goodResult(ModeOffline)
	r.Target.CurrentPlatform = "kubernetes"
	Judge(c, &r)
	if !r.Passed {
		t.Fatalf("matching current platform must pass: %v", r.Failures)
	}
	r = goodResult(ModeOffline)
	Judge(c, &r)
	if r.Passed || !strings.Contains(strings.Join(r.Failures, ";"), `current platform "none", want "kubernetes"`) {
		t.Errorf("a missed current platform must fail: %v", r.Failures)
	}
}

// The static-site case expects the context-aware outcome: S3/GCS behind a CDN, detected as static.
func TestStaticSiteCaseExpectsStaticRuntime(t *testing.T) {
	dir := filepath.Join("..", "..", "evals", "cases")
	if _, err := os.Stat(dir); err != nil {
		t.Skip("evals/cases not present")
	}
	cs, err := LoadCases(dir, []string{"static-site"})
	if err != nil {
		t.Fatal(err)
	}
	c := cs[0]
	if c.CurrentPlatform != "static" {
		t.Errorf("current_platform = %q, want static", c.CurrentPlatform)
	}
	for _, tgt := range []string{"aws:static", "gcp:static"} {
		cloud, rt, _ := strings.Cut(tgt, ":")
		if ok, issue := CheckTarget(c, cloud, rt); !ok {
			t.Errorf("%s must be allowed: %s", tgt, issue)
		}
	}
	for _, tgt := range []string{"aws:serverless-container", "aws:compose-host", "gcp:serverless-container", "aws:function"} {
		cloud, rt, _ := strings.Cut(tgt, ":")
		if ok, _ := CheckTarget(c, cloud, rt); ok {
			t.Errorf("%s must not be allowed for a static site", tgt)
		}
	}
}
