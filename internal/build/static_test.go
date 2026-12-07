package build

import (
	"context"
	"encoding/json"
	"path/filepath"
	"strings"
	"testing"
)

func TestStaticSitesParse(t *testing.T) {
	raw := json.RawMessage(`{"site": {"bucket": "shop-site", "source": "public", "distribution_id": "E123EXAMPLE"},
	  "docs": {"bucket": "shop-docs", "source": "docs/build"}}`)
	sites, err := StaticSites(raw)
	if err != nil {
		t.Fatal(err)
	}
	if len(sites) != 2 || sites[0].Service != "docs" || sites[1].DistributionID != "E123EXAMPLE" {
		t.Errorf("sites = %+v", sites)
	}
	if s, err := StaticSites(nil); err != nil || s != nil {
		t.Errorf("no output: %v %v", s, err)
	}
}

func TestSyncStaticWithInvalidation(t *testing.T) {
	repo := t.TempDir()
	put(t, repo, "public/index.html", "<h1>hi</h1>")
	f := &fakeAWS{}
	b := &Builder{Cfg: awsCfg(), RepoDir: repo, Run: f.run}
	if err := b.SyncStatic(context.Background(), StaticSite{Service: "site", Bucket: "shop-site", Source: "public", DistributionID: "E123EXAMPLE"}); err != nil {
		t.Fatal(err)
	}
	if len(f.calls) != 2 {
		t.Fatalf("want sync + invalidation, got %v", f.calls)
	}
	sync := strings.Join(f.calls[0].Args, " ")
	real, _ := filepath.EvalSymlinks(filepath.Join(repo, "public"))
	for _, want := range []string{"s3 sync " + real + " s3://shop-site/", "--delete", "--exclude .git/*", "--exclude .env*", "--exclude */.env*", "--region us-east-1"} {
		if !strings.Contains(sync, want) {
			t.Errorf("sync args %q missing %q", sync, want)
		}
	}
	if inv := strings.Join(f.calls[1].Args, " "); !strings.Contains(inv, "cloudfront create-invalidation --distribution-id E123EXAMPLE --paths /*") {
		t.Errorf("invalidation args: %s", inv)
	}
}

func TestSyncStaticWithoutDistributionAndOutsideRepo(t *testing.T) {
	repo := t.TempDir()
	put(t, repo, "public/index.html", "x")
	f := &fakeAWS{}
	b := &Builder{Cfg: awsCfg(), RepoDir: repo, Run: f.run}
	if err := b.SyncStatic(context.Background(), StaticSite{Service: "site", Bucket: "b", Source: "public"}); err != nil {
		t.Fatal(err)
	}
	if len(f.calls) != 1 || f.has("create-invalidation") {
		t.Errorf("no distribution id: sync only, got %v", f.calls)
	}
	if err := b.SyncStatic(context.Background(), StaticSite{Service: "site", Bucket: "b", Source: ".."}); err == nil {
		t.Error("a source outside the repository must be rejected")
	}
}
