package github

import (
	"context"
	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
)

func must(t *testing.T, err error) {
	t.Helper()
	if err != nil {
		t.Fatal(err)
	}
}

func write(t *testing.T, path, body string) {
	t.Helper()
	must(t, os.MkdirAll(filepath.Dir(path), 0o755))
	must(t, os.WriteFile(path, []byte(body), 0o644))
}

func newRepo(t *testing.T) (*Repo, string) {
	t.Helper()
	if _, err := exec.LookPath("git"); err != nil {
		t.Skip("git not installed")
	}
	bare := filepath.Join(t.TempDir(), "deployments.git")
	if out, err := exec.Command("git", "init", "--quiet", "--bare", "-b", "main", bare).CombinedOutput(); err != nil {
		t.Fatalf("%v %s", err, out)
	}
	return &Repo{Dir: filepath.Join(t.TempDir(), "clone"), CloneURL: bare, Base: "main", Run: ExecRunner(nil)}, bare
}

func deployment(t *testing.T) string {
	src := filepath.Join(t.TempDir(), "shop")
	write(t, filepath.Join(src, "deploy.yaml"), "app: shop\n")
	write(t, filepath.Join(src, "terraform", "main.tf"), "# main\n")
	write(t, filepath.Join(src, "terraform", "backend.hcl"), "bucket = \"x\"\n")
	write(t, filepath.Join(src, "terraform", ".terraform", "modules", "modules.json"), "{}")
	write(t, filepath.Join(src, "terraform", "terraform.tfstate"), "{}")
	write(t, filepath.Join(src, "build", "web", "Dockerfile"), "FROM nginx:1.29\n")
	write(t, filepath.Join(src, ".source"), "/Users/someone/repo\n")
	write(t, filepath.Join(src, ".state.json"), "{}")
	write(t, filepath.Join(src, "deploy.20260101T000000Z.yaml.bak"), "old\n")
	write(t, filepath.Join(src, "deploy.ai.yaml"), "draft\n")
	return src
}

func TestBranchSyncCommitPush(t *testing.T) {
	ctx := context.Background()
	r, bare := newRepo(t)
	must(t, r.Ensure(ctx)) // empty remote: base is initialised on first branch
	must(t, r.StartBranch(ctx, "infra-pilot/shop/RUN1"))
	copied, err := r.Sync(deployment(t), "shop")
	must(t, err)
	want := map[string]bool{"deploy.yaml": true, "terraform/main.tf": true, "terraform/backend.hcl": true, "build/web/Dockerfile": true}
	if len(copied) != len(want) {
		t.Fatalf("copied %v, want only %v", copied, want)
	}
	for _, c := range copied {
		if !want[c] {
			t.Fatalf("unexpected file published: %s", c)
		}
	}
	must(t, r.Write("shop", "PLAN.lock", []byte(`{"plan_fingerprint":"abc"}`)))
	sha, err := r.CommitAndPush(ctx, "shop", "infra-pilot/shop/RUN1", "deploy(shop): dev run RUN1")
	must(t, err)
	out, err := exec.Command("git", "--git-dir", bare, "rev-parse", "infra-pilot/shop/RUN1").Output()
	must(t, err)
	if strings.TrimSpace(string(out)) != sha {
		t.Fatalf("branch not pushed: remote %s local %s", out, sha)
	}
	files, _ := exec.Command("git", "--git-dir", bare, "ls-tree", "-r", "--name-only", sha).Output()
	for _, f := range []string{"deployments/shop/PLAN.lock", "deployments/shop/terraform/main.tf", "README.md"} {
		if !strings.Contains(string(files), f) {
			t.Errorf("%s missing from the pushed commit:\n%s", f, files)
		}
	}
	for _, f := range []string{".source", ".state.json", "tfstate", ".bak", "deploy.ai.yaml", ".terraform"} {
		if strings.Contains(string(files), f) {
			t.Errorf("%s must never be pushed:\n%s", f, files)
		}
	}

	// A second run starts from the updated base and keeps runs on separate branches.
	must(t, r.Ensure(ctx))
	must(t, r.StartBranch(ctx, "infra-pilot/shop/RUN2"))
	if b, _ := exec.Command("git", "-C", r.Dir, "branch", "--show-current").Output(); strings.TrimSpace(string(b)) != "infra-pilot/shop/RUN2" {
		t.Fatalf("wrong branch: %s", b)
	}
}

func TestSecretScanAborts(t *testing.T) {
	if _, err := exec.LookPath("gitleaks"); err != nil {
		t.Skip("gitleaks not installed")
	}
	ctx := context.Background()
	r, _ := newRepo(t)
	must(t, r.Ensure(ctx))
	must(t, r.StartBranch(ctx, "infra-pilot/shop/RUN1"))
	_, err := r.Sync(deployment(t), "shop")
	must(t, err)
	must(t, r.ScanSecrets(ctx, "shop"))
	// A fake AWS key assembled at runtime so this source file itself stays clean.
	key := "AKIA" + "QZ7XK2MR" + "5TB3LW6N" // base32 alphabet, like a real access key id
	must(t, r.Write("shop", "terraform/leak.tf", []byte("locals { k = \""+key+"\" }\n")))
	if err := r.ScanSecrets(ctx, "shop"); err == nil || !strings.Contains(err.Error(), "nothing was pushed") {
		t.Fatalf("a secret must abort the push, got %v", err)
	}
}

func TestSyncRefusesEscapingAppName(t *testing.T) {
	r := &Repo{Dir: t.TempDir()}
	if _, err := r.Sync(t.TempDir(), "../../etc"); err == nil {
		t.Fatal("an app name escaping the clone must be refused")
	}
}
