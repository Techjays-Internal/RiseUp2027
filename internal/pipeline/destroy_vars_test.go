package pipeline

import (
	"os"
	"path/filepath"
	"testing"
)

// A destroy run builds no images, so its retry plan must reuse the image var file of the
// latest run that built them (else Terraform fails with "Invalid index" on var.images).
func TestDestroyVarFilesFallsBackToLatestBuild(t *testing.T) {
	p := newTestP(t)
	build := p.RunDir("20261204T101657Z")
	destroy := p.RunDir("20261204T104000Z")
	for _, d := range []string{build, destroy} {
		if err := os.MkdirAll(d, 0o755); err != nil {
			t.Fatal(err)
		}
	}
	vf := filepath.Join(build, "images.tfvars.json")
	if err := os.WriteFile(vf, []byte(`{"images":{"web":"x"}}`), 0o644); err != nil {
		t.Fatal(err)
	}
	if got := p.destroyVarFiles(destroy); len(got) != 1 || got[0] != vf {
		t.Fatalf("destroy run: got %v, want [%s]", got, vf)
	}
	if got := p.destroyVarFiles(build); len(got) != 1 || got[0] != vf {
		t.Fatalf("build run: got %v", got)
	}
}
