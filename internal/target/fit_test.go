package target

import (
	"context"
	"strings"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/scan"
)

func withPlatform(p *scan.Profile, kind string, evidence ...string) *scan.Profile {
	p.CurrentPlatform = &scan.CurrentPlatform{Kind: kind, Evidence: evidence}
	return p
}

func TestStaticSiteFitRuleNeverAContainer(t *testing.T) {
	for _, from := range []string{"aws:serverless-container", "aws:function", "aws:compose-host", "gcp:serverless-container", "gcp:kubernetes"} {
		cloud, rt, _ := strings.Cut(from, ":")
		d := &Decision{Cloud: cloud, Runtime: rt}
		applyFitRules(d, withPlatform(profileWith(nil, nil), scan.PlatformStatic, "index.html"))
		if d.Runtime != "static" || d.Cloud != cloud || !strings.Contains(d.Adjusted, "index.html") {
			t.Errorf("%s: static site must become %s:static with the evidence, got %+v", from, cloud, d)
		}
	}
	d := &Decision{Cloud: "aws", Runtime: "static"}
	applyFitRules(d, withPlatform(profileWith(nil, nil), scan.PlatformStatic, "index.html"))
	if d.Adjusted != "" {
		t.Errorf("a static choice needs no adjustment: %q", d.Adjusted)
	}
}

func TestPgvectorDoesNotForceAContainer(t *testing.T) {
	prof := profileWith([]scan.Datastore{{Engine: "postgres"}}, []scan.Service{{Kind: "app", Name: "web"}, {Kind: "datastore", Name: "db", Image: "pgvector/pgvector:pg16"}})
	d := &Decision{Cloud: "gcp", Runtime: "serverless-container"}
	applyFitRules(d, prof)
	if d.Runtime != "serverless-container" || d.Adjusted != "" {
		t.Errorf("pgvector runs on Cloud SQL / RDS; Cloud Run stays: got %+v", d)
	}
}

func TestCurrentPlatformWarnings(t *testing.T) {
	prof := withPlatform(profileWith(nil, []scan.Service{{Kind: "app", Name: "web"}, {Kind: "app", Name: "worker"}}),
		scan.PlatformComposeServer, "docker-compose.server.yml", "deploy/aws/deploy.sh")
	d := &Decision{Cloud: "aws", Runtime: "serverless-container"}
	applyFitRules(d, prof)
	if d.Runtime != "serverless-container" || d.Adjusted != "" {
		t.Fatalf("a compose server mismatch is a warning, not a correction: %+v", d)
	}
	if len(d.Warnings) != 1 || !strings.Contains(d.Warnings[0], "aws:compose-host") || !strings.Contains(d.Warnings[0], "deploy/aws/deploy.sh") {
		t.Errorf("want a compose-host warning with evidence, got %v", d.Warnings)
	}
	d = &Decision{Cloud: "aws", Runtime: "compose-host"}
	applyFitRules(d, prof)
	if len(d.Warnings) != 0 {
		t.Errorf("keeping the current platform needs no warning: %v", d.Warnings)
	}
}

func TestPlatformRuntime(t *testing.T) {
	cases := map[[2]string]string{
		{"aws", scan.PlatformComposeServer}: "compose-host",
		{"gcp", scan.PlatformComposeServer}: "vm",
		{"aws", scan.PlatformVercel}:        "serverless-container",
		{"gcp", scan.PlatformVercel}:        "serverless-container",
		{"aws", scan.PlatformStatic}:        "static",
		{"aws", scan.PlatformSAM}:           "function",
		{"gcp", scan.PlatformSAM}:           "",
		{"aws", scan.PlatformServerless}:    "function",
		{"aws", scan.PlatformKubernetes}:    "kubernetes",
		{"aws", scan.PlatformContainer}:     "",
	}
	for in, want := range cases {
		got := PlatformRuntime(in[0], in[1])
		if got != want {
			t.Errorf("%v: got %q want %q", in, got, want)
		}
		if got != "" && !strings.Contains(strings.Join(Supported, " "), in[0]+":"+got) {
			t.Errorf("%v maps to unsupported %s:%s", in, in[0], got)
		}
	}
}

func TestChooseOffersNewRuntimes(t *testing.T) {
	c := &config.Config{Root: t.TempDir()}
	f := &fakeLLM{reply: `{"cloud":"aws","runtime":"compose-host","reason":"runs on a compose server today","estimates":[],"alternatives":[]}`}
	d, err := Choose(context.Background(), f, c, withPlatform(profileWith(nil, []scan.Service{{Kind: "app", Name: "web"}}), scan.PlatformComposeServer, "docker-compose.server.yml"))
	if err != nil {
		t.Fatal(err)
	}
	if d.Runtime != "compose-host" || !strings.Contains(f.got.Prompt, "aws:compose-host") || !strings.Contains(f.got.Prompt, "current_platform") {
		t.Errorf("compose-host must be offered and the current platform shown: %+v", d)
	}
}
