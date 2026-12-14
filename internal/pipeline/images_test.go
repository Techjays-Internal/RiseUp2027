package pipeline

import (
	"context"
	"os"
	"path/filepath"
	"testing"
)

func TestEcrRepoTag(t *testing.T) {
	cases := []struct {
		ref, repo, tag string
		ok             bool
	}{
		{"123456789012.dkr.ecr.us-east-1.amazonaws.com/static-site/web:d4bfe79376d2", "static-site/web", "d4bfe79376d2", true},
		{"postgres:16-alpine", "", "", false},
		{"docker.io/library/redis:7", "", "", false},
		{"123456789012.dkr.ecr.us-east-1.amazonaws.com/app/web", "", "", false},
	}
	for _, c := range cases {
		repo, tag, ok := ecrRepoTag(c.ref)
		if repo != c.repo || tag != c.tag || ok != c.ok {
			t.Errorf("%s: got %q %q %v", c.ref, repo, tag, ok)
		}
	}
}

// A destroy deletes the ECR repositories; an unchanged repository must then rebuild, not reuse.
func TestImagesStillPushed(t *testing.T) {
	p := newTestP(t)
	vf := filepath.Join(t.TempDir(), "images.tfvars.json")
	if err := os.WriteFile(vf, []byte(`{"images":{"web":"123456789012.dkr.ecr.us-east-1.amazonaws.com/shop/web:abc","db":"postgres:16-alpine"}}`), 0o644); err != nil {
		t.Fatal(err)
	}
	orig := ecrImageExists
	defer func() { ecrImageExists = orig }()

	var asked []string
	ecrImageExists = func(_ context.Context, _ *P, repo, tag string) bool {
		asked = append(asked, repo+":"+tag)
		return false
	}
	if p.imagesStillPushed(context.Background(), vf) {
		t.Fatal("deleted image reported as present")
	}
	if len(asked) != 1 || asked[0] != "shop/web:abc" {
		t.Fatalf("checked %v, want only the ECR image", asked)
	}

	ecrImageExists = func(context.Context, *P, string, string) bool { return true }
	if !p.imagesStillPushed(context.Background(), vf) {
		t.Fatal("present image reported as missing")
	}
	if p.imagesStillPushed(context.Background(), filepath.Join(t.TempDir(), "missing.json")) {
		t.Fatal("missing var file must not be reused")
	}
}
