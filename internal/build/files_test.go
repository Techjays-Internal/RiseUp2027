package build

import (
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/spec"
)

const composeNginx = `server {
    listen 80;
    resolver 127.0.0.11 valid=10s ipv6=off;
    location /api/v1/ {
        set $upstream_backend backend;
        proxy_pass http://$upstream_backend:9000;
    }
    location /lab/ {
        set $lab_upstream "example.org";
        proxy_pass https://$lab_upstream;
    }
}
`

func TestWriteFilesAdaptsNginxForKubernetes(t *testing.T) {
	repo, tf := t.TempDir(), t.TempDir()
	os.WriteFile(filepath.Join(repo, "ingress.conf"), []byte(composeNginx), 0o644)
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "kubernetes"}, Services: []spec.Service{
		{Name: "backend"},
		{Name: "ingress", Files: []spec.File{{Path: "/etc/nginx/templates/default.conf.template", Source: "ingress.conf"}}},
	}}
	if err := WriteFiles(repo, tf, s); err != nil {
		t.Fatal(err)
	}
	if FilePath("ingress", "/etc/nginx/templates/default.conf.template") != "files/ingress/default.conf.template" {
		t.Fatal("unexpected file path")
	}
	b, err := os.ReadFile(filepath.Join(tf, "files/ingress/default.conf.template"))
	if err != nil {
		t.Fatal(err)
	}
	got := string(b)
	for _, want := range []string{"resolver ${NGINX_LOCAL_RESOLVERS} valid=10s ipv6=off;",
		"set $upstream_backend backend.default.svc.cluster.local;", `set $lab_upstream "example.org";`} {
		if !strings.Contains(got, want) {
			t.Errorf("missing %q in:\n%s", want, got)
		}
	}
}

func TestWriteFilesKeepsNonKubernetesContent(t *testing.T) {
	repo, tf := t.TempDir(), t.TempDir()
	os.WriteFile(filepath.Join(repo, "ingress.conf"), []byte(composeNginx), 0o644)
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "vm"}, Services: []spec.Service{
		{Name: "backend"}, {Name: "ingress", Files: []spec.File{{Path: "/etc/nginx/conf.d/default.conf", Source: "ingress.conf"}}}}}
	if err := WriteFiles(repo, tf, s); err != nil {
		t.Fatal(err)
	}
	if b, _ := os.ReadFile(filepath.Join(tf, "files/ingress/default.conf")); string(b) != composeNginx {
		t.Error("non-Kubernetes files must be copied unchanged")
	}
	s.Services[1].Files[0].Source = "missing.conf"
	if err := WriteFiles(repo, tf, s); err == nil {
		t.Error("a missing source file must be an error")
	}
}

func TestAdaptNginxECS(t *testing.T) {
	in := "resolver 127.0.0.11 valid=10s ipv6=off;\nset $upstream_backend backend;\nset $x other;\n"
	got := AdaptNginxECS(in, map[string]bool{"backend": true}, "shop")
	want := "resolver 169.254.169.253 valid=10s ipv6=off;\nset $upstream_backend backend.shop.local;\nset $x other;\n"
	if got != want {
		t.Fatalf("got %q", got)
	}
}

func TestReplaceHostUpstream(t *testing.T) {
	s := &spec.Spec{App: "shop", Services: []spec.Service{{Name: "docs", Port: 3000}, {Name: "web", Port: 8080}}}
	got := replaceHostUpstream("proxy_pass http://host.docker.internal:3000; x host.docker.internal:9999", s, ".shop.local")
	if got != "proxy_pass http://docs.shop.local:3000; x host.docker.internal:9999" {
		t.Fatalf("got %q", got)
	}
}

func TestReplaceHostUpstreamByLocation(t *testing.T) {
	s := &spec.Spec{App: "shop", Services: []spec.Service{{Name: "web", Port: 3000}, {Name: "docs", Port: 3000}}}
	in := "location /docs/ {\n  proxy_pass http://host.docker.internal:3000;\n}\nlocation /x/ {\n  proxy_pass http://host.docker.internal:3000;\n}"
	got := replaceHostUpstream(in, s, ".shop.local")
	want := "location /docs/ {\n  proxy_pass http://docs.shop.local:3000;\n}\nlocation /x/ {\n  set $host_upstream host.docker.internal; proxy_pass http://$host_upstream:3000;\n}"
	if got != want {
		t.Fatalf("got %q", got)
	}
}

func TestReplaceHostUpstreamPerRequest(t *testing.T) {
	s := &spec.Spec{App: "shop", Services: []spec.Service{{Name: "docs", Port: 3000}}}
	got := replaceHostUpstream("resolver 1.2.3.4;\nproxy_pass http://host.docker.internal:3000;", s, ".shop.local")
	want := "resolver 1.2.3.4;\nset $up_docs docs.shop.local; proxy_pass http://$up_docs:3000;"
	if got != want {
		t.Fatalf("got %q", got)
	}
}

func TestRepoFileStaysInsideRepository(t *testing.T) {
	repo, outside := t.TempDir(), t.TempDir()
	secret := filepath.Join(outside, "credentials")
	if err := os.WriteFile(secret, []byte("not for the repo"), 0o600); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(filepath.Join(repo, "nginx.conf"), []byte("server {}"), 0o644); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink(secret, filepath.Join(repo, "escape.conf")); err != nil {
		t.Fatal(err)
	}
	if err := os.Symlink("nginx.conf", filepath.Join(repo, "alias.conf")); err != nil {
		t.Fatal(err)
	}
	if err := os.Mkdir(filepath.Join(repo, "dir"), 0o755); err != nil {
		t.Fatal(err)
	}
	for _, ok := range []string{"nginx.conf", "alias.conf"} {
		if _, err := repoFile(repo, ok); err != nil {
			t.Errorf("%s: %v", ok, err)
		}
	}
	for _, bad := range []string{"escape.conf", "../" + filepath.Base(outside) + "/credentials", "dir", "missing"} {
		if _, err := repoFile(repo, bad); err == nil {
			t.Errorf("%s: expected an error", bad)
		}
	}
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}, Services: []spec.Service{
		{Name: "web", Files: []spec.File{{Source: "escape.conf", Path: "/etc/nginx/conf.d/default.conf"}}},
	}}
	if err := WriteFiles(repo, t.TempDir(), s); err == nil || !strings.Contains(err.Error(), "outside the repository") {
		t.Errorf("a symlink out of the repository must not be staged: %v", err)
	}
}
