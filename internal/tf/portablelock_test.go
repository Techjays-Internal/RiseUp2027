package tf

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestEnsurePortableLockAddsCachedHashes(t *testing.T) {
	t.Setenv("TF_PLUGIN_CACHE_DIR", t.TempDir())
	dir := t.TempDir()
	lock := `provider "registry.terraform.io/hashicorp/random" {
  version     = "3.9.1"
  constraints = "~> 3.6"
  hashes = [
    "h1:mac-only=",
  ]
}
`
	if err := os.WriteFile(filepath.Join(dir, ".terraform.lock.hcl"), []byte(lock), 0o644); err != nil {
		t.Fatal(err)
	}
	cache := hashCacheFile("registry.terraform.io/hashicorp/random", "3.9.1")
	_ = os.MkdirAll(filepath.Dir(cache), 0o755)
	_ = os.WriteFile(cache, []byte("h1:linux=\nzh:abc\nzh:def\n"), 0o644)

	r := &Runner{Bin: "terraform-not-needed", Dir: dir}
	if err := r.EnsurePortableLock(context.Background()); err != nil {
		t.Fatal(err)
	}
	b, _ := os.ReadFile(filepath.Join(dir, ".terraform.lock.hcl"))
	got := string(b)
	for _, want := range []string{`"h1:mac-only="`, `"h1:linux="`, `"zh:abc"`, `"zh:def"`, `version     = "3.9.1"`} {
		if !strings.Contains(got, want) {
			t.Fatalf("missing %s in\n%s", want, got)
		}
	}
	// a second run changes nothing (zh: hashes present)
	if err := r.EnsurePortableLock(context.Background()); err != nil {
		t.Fatal(err)
	}
	b2, _ := os.ReadFile(filepath.Join(dir, ".terraform.lock.hcl"))
	if string(b2) != got {
		t.Fatal("second run changed the lock file")
	}
}
