package registry

import (
	"context"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync/atomic"
	"testing"
)

const albLatest = `{"id":"terraform-aws-modules/alb/aws/10.5.1","namespace":"terraform-aws-modules","name":"alb","provider":"aws",
"version":"10.5.1","versions":["9.0.0","10.4.0","10.5.0","10.5.1"],"source":"https://github.com/terraform-aws-modules/terraform-aws-alb",
"root":{"inputs":[{"name":"vpc_id","type":"string","description":"VPC","default":"","required":false},
{"name":"name","type":"string","description":"Name of the LB","default":"","required":true}],
"outputs":[{"name":"dns_name","description":"The DNS name of the load balancer"}],
"resources":[{"name":"this","type":"aws_lb"},{"name":"this","type":"aws_lb_listener"}],
"provider_dependencies":[{"source":"hashicorp/aws","version":">= 6.28"}]}}`

func server(t *testing.T, hits *int32) *httptest.Server {
	return httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		atomic.AddInt32(hits, 1)
		switch r.URL.Path {
		case "/v1/modules/terraform-aws-modules/alb/aws", "/v1/modules/terraform-aws-modules/alb/aws/10.5.1":
			w.Write([]byte(albLatest))
		case "/v1/providers/hashicorp/aws":
			w.Write([]byte(`{"version":"6.74.0"}`))
		default:
			http.NotFound(w, r)
		}
	}))
}

func TestModuleLatestAndCache(t *testing.T) {
	var hits int32
	srv := server(t, &hits)
	defer srv.Close()
	c := &Client{BaseURL: srv.URL, HTTP: srv.Client(), CacheDir: t.TempDir()}
	m, err := c.Module(context.Background(), "terraform-aws-modules/alb/aws", "")
	if err != nil {
		t.Fatal(err)
	}
	if m.Version != "10.5.1" || len(m.Root.Inputs) != 2 {
		t.Fatalf("unexpected module: %+v", m)
	}
	// An exact version now comes from the cache: no HTTP call.
	before := atomic.LoadInt32(&hits)
	if _, err := c.Module(context.Background(), "terraform-aws-modules/alb/aws", "10.5.1"); err != nil {
		t.Fatal(err)
	}
	if atomic.LoadInt32(&hits) != before {
		t.Error("exact version should be served from cache")
	}
	d := m.Describe()
	for _, want := range []string{`version = "10.5.1"`, "`name` (string, REQUIRED)", "dns_name", "aws_lb, aws_lb_listener", ">= 6.28"} {
		if !strings.Contains(d, want) {
			t.Errorf("Describe missing %q:\n%s", want, d)
		}
	}
	if strings.Index(d, "`name`") > strings.Index(d, "`vpc_id`") {
		t.Error("required inputs must be listed first")
	}
}

func TestModuleErrors(t *testing.T) {
	var hits int32
	srv := server(t, &hits)
	defer srv.Close()
	c := &Client{BaseURL: srv.URL, HTTP: srv.Client()}
	if _, err := c.Module(context.Background(), "terraform-aws-modules/nope/aws", ""); err == nil {
		t.Error("missing module should error")
	}
	for _, bad := range []string{"alb", "a/b", "../x/y/z", "a/b/c/d", "https://evil/x/y"} {
		if _, _, _, err := ParseRef(bad); err == nil {
			t.Errorf("ParseRef(%q) should fail", bad)
		}
	}
}

func TestLatestProviderAndNewer(t *testing.T) {
	var hits int32
	srv := server(t, &hits)
	defer srv.Close()
	c := &Client{BaseURL: srv.URL, HTTP: srv.Client()}
	v, err := c.LatestProvider(context.Background(), "hashicorp", "aws")
	if err != nil || v != "6.74.0" {
		t.Fatalf("got %q %v", v, err)
	}
	got := NewerVersions([]string{"9.0.0", "10.4.0", "10.5.0", "10.5.1", "10.10.0"}, "10.5.0")
	if strings.Join(got, ",") != "10.10.0,10.5.1" {
		t.Errorf("NewerVersions = %v", got)
	}
}

const schemaJSON = `{"format_version":"1.0","provider_schemas":{"registry.terraform.io/hashicorp/aws":{
"provider":{"version":0,"block":{}},
"resource_schemas":{
 "aws_lb":{"version":0,"block":{"attributes":{
   "name":{"type":"string","optional":true},
   "internal":{"type":"bool","optional":true},
   "arn":{"type":"string","computed":true},
   "subnets":{"type":["set","string"],"optional":true}},
  "block_types":{"access_logs":{"nesting_mode":"list","max_items":1,"block":{"attributes":{"bucket":{"type":"string","required":true}}}}}}},
 "aws_s3_bucket":{"version":0,"block":{"attributes":{"bucket":{"type":"string","optional":true}}}}}}}}`

func TestSchemaFiltering(t *testing.T) {
	s, err := ParseSchemas([]byte(schemaJSON))
	if err != nil {
		t.Fatal(err)
	}
	if !s.ResourceTypes()["aws_lb"] || s.ResourceTypes()["aws_nope"] {
		t.Fatal("ResourceTypes wrong")
	}
	d, unknown := s.Describe([]string{"aws_lb", "aws_nope"})
	if len(unknown) != 1 || unknown[0] != "aws_nope" {
		t.Errorf("unknown = %v", unknown)
	}
	if strings.Contains(d, "aws_s3_bucket") {
		t.Error("only requested types may be described")
	}
	for _, want := range []string{"## Resource aws_lb", "`name` string (optional)", "`subnets` set of string (optional)", "block `access_logs`", "`bucket` string (REQUIRED)"} {
		if !strings.Contains(d, want) {
			t.Errorf("Describe missing %q:\n%s", want, d)
		}
	}
	if strings.Contains(d, "`arn`") {
		t.Error("read-only (computed) attributes must be omitted")
	}
}

// SEC-18: the registry client has a timeout and never follows a redirect.
func TestRegistryRefusesRedirects(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, "http://example.invalid/elsewhere", http.StatusFound)
	}))
	defer srv.Close()
	for _, hc := range []*http.Client{nil, New("").HTTP} {
		c := &Client{BaseURL: srv.URL, HTTP: hc}
		var v map[string]any
		if err := c.get(context.Background(), "/v1/modules/x", &v); err == nil || !strings.Contains(err.Error(), "redirect refused") {
			t.Fatalf("redirect must be refused: %v", err)
		}
	}
	if hc := New("").HTTP; hc.Timeout == 0 || hc.CheckRedirect == nil {
		t.Fatalf("registry client needs a timeout and a redirect check: %+v", hc)
	}
}
