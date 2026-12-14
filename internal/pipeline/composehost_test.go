package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/build"
	"infra-pilot/internal/execx"
)

// fakeBuilder routes the compose-host and static steps' AWS CLI calls to fn (no AWS in tests).
func fakeBuilder(t *testing.T, fn build.Runner) {
	old := builderFor
	builderFor = func(p *P, repo string) *build.Builder {
		b := old(p, repo)
		b.Run = fn
		return b
	}
	t.Cleanup(func() { builderFor = old })
}

const hostPlan = `{"planned_values": {"root_module": {"child_modules": [
  {"address": "module.bundle", "resources": [{"type": "aws_s3_bucket", "values": {"bucket": "shop-bundle"}}]}]}},
 "configuration": {"root_module": {"module_calls": {"host": {"source": "../../modules/aws/ec2-compose-host",
  "expressions": {"bundle_bucket": {"references": ["module.bundle.bucket_name", "module.bundle"]}}}}}}}`

// First deploy: the bundle bucket does not exist before apply, so the upload waits until after it.
func TestUploadBundleAroundApply(t *testing.T) {
	p := newTestP(t)
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	bundle := filepath.Join(p.RunDir(r.ID), "bundle.tar.gz")
	write(t, bundle, "tar.gz bytes")
	write(t, filepath.Join(p.RunDir(r.ID), "plan.json"), hostPlan)
	r.Bundle = &build.Bundle{Key: "bundles/shop/dev/0123456789abcdef.tar.gz", Path: bundle}

	var calls []string
	bucketExists := false
	fakeBuilder(t, func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
		calls = append(calls, strings.Join(c.Args, " "))
		switch {
		case c.Args[1] == "head-bucket" && !bucketExists:
			return execx.Result{}, errors.New("Not Found")
		case c.Args[1] == "head-object":
			return execx.Result{}, errors.New("Not Found")
		}
		return execx.Result{}, nil
	})
	if err := p.uploadBundle(context.Background(), r, true); err != nil {
		t.Fatal(err)
	}
	if r.Bundle.Uploaded || strings.Contains(strings.Join(calls, "\n"), "s3 cp") {
		t.Fatalf("before apply with no bucket: nothing uploaded, calls %v", calls)
	}
	bucketExists = true // the apply created it
	if err := p.uploadBundle(context.Background(), r, false); err != nil {
		t.Fatal(err)
	}
	if !r.Bundle.Uploaded || r.Bundle.Bucket != "shop-bundle" || !strings.Contains(strings.Join(calls, "\n"), "s3 cp "+bundle+" s3://shop-bundle/bundles/shop/dev/0123456789abcdef.tar.gz") {
		t.Fatalf("after apply: uploaded to the plan's bucket, calls %v", calls)
	}
	n := len(calls)
	if err := p.uploadBundle(context.Background(), r, false); err != nil || len(calls) != n {
		t.Errorf("an uploaded bundle is not uploaded again: %v %v", err, calls[n:])
	}
}

func TestSyncStaticSitesFromOutputs(t *testing.T) {
	p := newTestP(t)
	repo := t.TempDir()
	write(t, filepath.Join(repo, "site", "index.html"), "<h1>ok</h1>")
	r, err := p.newRun("dev", "deploy")
	if err != nil {
		t.Fatal(err)
	}
	r.Repo = repo
	var calls []string
	fakeBuilder(t, func(ctx context.Context, c execx.Cmd) (execx.Result, error) {
		calls = append(calls, strings.Join(c.Args, " "))
		return execx.Result{}, nil
	})
	outs := map[string]json.RawMessage{"static_sites": json.RawMessage(`{"web": {"bucket": "shop-site", "source": "site", "distribution_id": "E123EXAMPLE"}}`)}
	if err := p.syncStaticSites(context.Background(), r, outs); err != nil {
		t.Fatal(err)
	}
	if len(calls) != 2 || !strings.HasPrefix(calls[0], "s3 sync ") || !strings.Contains(calls[0], "--delete") || !strings.HasPrefix(calls[1], "cloudfront create-invalidation") {
		t.Errorf("want sync then invalidation, got %v", calls)
	}
	calls = nil
	if err := p.syncStaticSites(context.Background(), r, map[string]json.RawMessage{}); err != nil || len(calls) != 0 {
		t.Errorf("no static_sites output: nothing to do (%v, %v)", err, calls)
	}
}
