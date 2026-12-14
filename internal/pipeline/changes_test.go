package pipeline

import (
	"context"
	"errors"
	"io"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

func write(t *testing.T, path, body string) {
	t.Helper()
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(path, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestRepoFingerprintPlainDirectory(t *testing.T) {
	ctx := context.Background()
	repo := t.TempDir()
	write(t, filepath.Join(repo, "app.py"), "print(1)\n")
	write(t, filepath.Join(repo, "node_modules", "x.js"), "ignored")
	a, err := repoFingerprint(ctx, repo)
	if err != nil {
		t.Fatal(err)
	}
	b, _ := repoFingerprint(ctx, repo)
	if a != b {
		t.Fatal("unchanged repository must keep its fingerprint")
	}
	write(t, filepath.Join(repo, "node_modules", "x.js"), "still ignored, different size")
	if c, _ := repoFingerprint(ctx, repo); c != a {
		t.Fatal("dependency folders must not affect the fingerprint")
	}
	time.Sleep(10 * time.Millisecond)
	write(t, filepath.Join(repo, "app.py"), "print(2)  # changed\n")
	if d, _ := repoFingerprint(ctx, repo); d == a {
		t.Fatal("a code change must change the fingerprint")
	}
}

func TestRepoFingerprintGit(t *testing.T) {
	if _, err := exec.LookPath("git"); err != nil {
		t.Skip("git not installed")
	}
	ctx := context.Background()
	repo := t.TempDir()
	write(t, filepath.Join(repo, "main.go"), "package main\n")
	for _, args := range [][]string{{"init", "-q"}, {"add", "."}, {"-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "init"}} {
		if out, err := exec.Command("git", append([]string{"-C", repo}, args...)...).CombinedOutput(); err != nil {
			t.Fatalf("git %v: %v %s", args, err, out)
		}
	}
	a, _ := repoFingerprint(ctx, repo)
	write(t, filepath.Join(repo, "main.go"), "package main\n// edit 1\n")
	b, _ := repoFingerprint(ctx, repo)
	write(t, filepath.Join(repo, "main.go"), "package main\n// edit 2\n")
	c, _ := repoFingerprint(ctx, repo)
	if a == b || b == c {
		t.Fatalf("uncommitted edits must change the fingerprint: %s %s %s", a, b, c)
	}
}

func newTestP(t *testing.T) *P {
	root := t.TempDir()
	return New(&config.Config{Root: root}, "shop", io.Discard)
}

func TestReusePlanOnlyWhenNothingChanged(t *testing.T) {
	p := newTestP(t)
	write(t, p.SpecPath(), "apiVersion: infra-pilot/v1\napp: shop\nenvironment: dev\ntarget: {cloud: aws, runtime: serverless-container, region: us-east-1}\nservices:\n  - {name: web, image: nginx:1.29, port: 80, public: true, health_path: /, cpu: 256, memory: 512, replicas: 1}\n")
	write(t, filepath.Join(p.TFDir(), "main.tf"), "# tf\n")
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r.Outcome = "awaiting approval"
	if err := p.save(r); err != nil {
		t.Fatal(err)
	}
	write(t, filepath.Join(p.RunDir(r.ID), "plan.bin"), "plan")
	prev := State{RepoFingerprint: "fp", SpecHash: p.specHash(), TerraformHash: p.terraformHash(), PlanRun: r.ID}
	ch := &changes{repoFP: "fp", prev: prev}

	if _, got, ok := p.reusePlan(ch, false, false); !ok || got.ID != r.ID {
		t.Fatal("an unchanged deployment must reuse its reviewed plan")
	}
	if _, _, ok := p.reusePlan(ch, false, true); ok {
		t.Fatal("--regenerate must force a new plan")
	}
	write(t, filepath.Join(p.TFDir(), "main.tf"), "# tf edited\n")
	if _, _, ok := p.reusePlan(ch, false, false); ok {
		t.Fatal("edited Terraform must force a new plan")
	}
	write(t, filepath.Join(p.TFDir(), "main.tf"), "# tf\n")
	r.Outcome = "not approved: approval declined"
	_ = p.save(r)
	if _, _, ok := p.reusePlan(ch, false, false); !ok {
		t.Fatal("a declined plan was never applied and must stay reusable")
	}
	r.Outcome = "deployed and healthy"
	_ = p.save(r)
	if _, _, ok := p.reusePlan(ch, false, false); ok {
		t.Fatal("an already-applied plan must never be reused")
	}
}

func TestBackupSpecKeepsHumanEdits(t *testing.T) {
	p := newTestP(t)
	write(t, p.SpecPath(), "human edits\n")
	b := p.backupSpec()
	got, err := os.ReadFile(b)
	if err != nil || string(got) != "human edits\n" {
		t.Fatalf("backup missing or wrong: %q %v", got, err)
	}
}

func TestSameJSONIgnoresFormatting(t *testing.T) {
	if !sameJSON([]byte(`{"a":1,"b":[2]}`), []byte("{\n  \"b\": [2],\n  \"a\": 1\n}")) {
		t.Fatal("formatting and key order must not count as a change")
	}
	if sameJSON([]byte(`{"a":1}`), []byte(`{"a":2}`)) {
		t.Fatal("a value change must count")
	}
}

func TestNoChanges(t *testing.T) {
	for _, c := range []struct {
		r    *Run
		want bool
	}{
		{nil, false},
		{&Run{}, false}, // no plan yet
		{&Run{Plan: &tf.Summary{NoOp: 12}}, true},
		{&Run{Plan: &tf.Summary{Update: 1}}, false},
		{&Run{Plan: &tf.Summary{Delete: 1}}, false},
	} {
		if got := NoChanges(c.r); got != c.want {
			t.Errorf("NoChanges(%+v) = %v, want %v", c.r, got, c.want)
		}
	}
}

// An empty deploy plan is neither approved nor applied: the run is "up to date", shows the
// current URLs and succeeds (exit code 0).
func TestEmptyDeployPlanSkipsApprovalAndApply(t *testing.T) {
	p, s, r, rec, applied := approvalFixture(t, false)
	r.Plan = &tf.Summary{NoOp: 9}
	asked := false
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { asked = true; return true, nil }
	p.LiveURLs = func(context.Context, *spec.Spec) ([]string, error) {
		return []string{"http://shop.example/", "http://shop.example/"}, nil
	}
	var ui strings.Builder
	p.UI = &ui
	if err := p.Finish(context.Background(), s, r, nil); err != nil {
		t.Fatalf("empty plan must succeed: %v", err)
	}
	if asked || *applied != nil || r.Approval != nil {
		t.Fatalf("no approval or apply for an empty plan: asked=%v applied=%v", asked, *applied)
	}
	if r.Outcome != OutcomeUpToDate || len(r.Live) != 2 {
		t.Fatalf("outcome %q live %v", r.Outcome, r.Live)
	}
	if !strings.Contains(ui.String(), "Already up to date — nothing to deploy") {
		t.Errorf("line output must say so:\n%s", ui.String())
	}
	last := rec.ev[len(rec.ev)-1]
	if last.Kind != EventResult || last.Result.Outcome != OutcomeUpToDate || last.Result.Err != "" {
		t.Fatalf("result event wrong: %+v", last.Result)
	}
	if eps := last.Result.Endpoints(); len(eps) != 1 || eps[0] != "http://shop.example/" {
		t.Errorf("live URLs must reach the result (deduplicated): %v", eps)
	}
	box := ResultBox(last.Result, BoxOptions{})
	for _, w := range []string{"✓ shop already up to date — nothing to deploy", "Live      http://shop.example/", "Remove    infra-pilot destroy shop"} {
		if !strings.Contains(box, w) {
			t.Errorf("box missing %q:\n%s", w, box)
		}
	}
	html, err := os.ReadFile(p.ReportPath(r.ID))
	if err != nil || !strings.Contains(string(html), "No changes — infrastructure already matches") || !strings.Contains(string(html), "http://shop.example/") {
		t.Errorf("report must be refreshed with the no-change status and the live URL (err %v)", err)
	}
}

// Missing endpoints do not fail an up-to-date run.
func TestEmptyDeployPlanWithoutEndpointsStillSucceeds(t *testing.T) {
	p, s, r, _, applied := approvalFixture(t, false)
	r.Plan = &tf.Summary{}
	p.LiveURLs = func(context.Context, *spec.Spec) ([]string, error) { return nil, errors.New("no public endpoint") }
	if err := p.Finish(context.Background(), s, r, nil); err != nil || *applied != nil || r.Outcome != OutcomeUpToDate {
		t.Fatalf("err=%v applied=%v outcome=%q", err, *applied, r.Outcome)
	}
}

func TestEmptyDestroyPlanSaysNothingToDestroy(t *testing.T) {
	p, s, r, rec, applied := approvalFixture(t, false)
	r.Kind = "destroy"
	r.Plan = &tf.Summary{}
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { t.Fatal("must not ask"); return false, nil }
	p.LiveURLs = func(context.Context, *spec.Spec) ([]string, error) {
		t.Fatal("destroy reads no endpoints")
		return nil, nil
	}
	if err := p.Finish(context.Background(), s, r, nil); err != nil || *applied != nil {
		t.Fatalf("err=%v applied=%v", err, *applied)
	}
	if r.Outcome != OutcomeNothingToDestroy {
		t.Fatalf("outcome %q", r.Outcome)
	}
	box := ResultBox(rec.ev[len(rec.ev)-1].Result, BoxOptions{})
	if !strings.Contains(box, "✓ shop: nothing to destroy") || !strings.Contains(box, "Deploy    infra-pilot deploy shop") || strings.Contains(box, "Remove") {
		t.Errorf("box:\n%s", box)
	}
}

// A plan with changes still goes to approval.
func TestPlanWithChangesStillAsksForApproval(t *testing.T) {
	p, s, r, _, applied := approvalFixture(t, false)
	r.Plan = &tf.Summary{Update: 1}
	asked := false
	p.ApproveFunc = func(context.Context, ApprovalRequest) (bool, error) { asked = true; return true, nil }
	if err := p.Finish(context.Background(), s, r, nil); err != nil || !asked || *applied == nil {
		t.Fatalf("err=%v asked=%v applied=%v", err, asked, *applied)
	}
}

func TestSameProfileIgnoresSchemaVersion(t *testing.T) {
	v1 := []byte(`{"schema_version":"1","repo":"llm-gateway-demo","services":[{"name":"gateway","port":4000}]}`)
	v2 := []byte("{\n  \"schema_version\": \"2\",\n  \"repo\": \"llm-gateway-demo\",\n  \"services\": [{\"name\": \"gateway\", \"port\": 4000}]\n}")
	if !sameProfile(v1, v2) {
		t.Error("a schema_version bump alone must not count as a structure change")
	}
	moved := []byte(`{"schema_version":"2","repo":"llm-gateway-demo","services":[{"name":"gateway","port":8080}]}`)
	if sameProfile(v1, moved) {
		t.Error("a changed port is a structure change")
	}
	if sameProfile([]byte(`not json`), v1) {
		t.Error("an unreadable profile counts as changed")
	}
}
