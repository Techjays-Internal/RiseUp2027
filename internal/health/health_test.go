package health

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"sync"
	"testing"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

func noSleep(time.Duration) {}

func TestEndpointChecksCloudRunAndFunctions(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "serverless-container"}, Services: []spec.Service{
		{Name: "web", Public: true, HealthPath: "/healthz"},
		{Name: "api"},
		{Name: "worker"}, // no endpoint
	}}
	var mu sync.Mutex
	var urls []string
	c := &Checker{Cloud: "gcp", Wait: time.Second, Sleep: noSleep,
		Endpoints: map[string]string{"web": "http://web.run.local:4588", "api": "http://api.run.local:4588"},
		HTTPGet: func(ctx context.Context, url string) (int, error) {
			mu.Lock()
			urls = append(urls, url)
			mu.Unlock()
			if strings.Contains(url, "api") {
				return 404, nil // routed but no handler at "/": the service is alive
			}
			return 200, nil
		}}
	got := c.Run(context.Background(), s)
	if len(got) != 3 || !got[0].OK || !got[1].OK || !got[2].Skipped {
		t.Fatalf("unexpected checks: %+v", got)
	}
	if !slices.Contains(urls, "http://web.run.local:4588/healthz") { // checks run concurrently: order is not fixed
		t.Errorf("health path not appended: %v", urls)
	}
}

func TestEndpointFailsOn5xx(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "vm"}, Services: []spec.Service{{Name: "app"}}}
	c := &Checker{Wait: 0, Sleep: noSleep, Endpoints: map[string]string{"app": "http://x"},
		HTTPGet: func(ctx context.Context, url string) (int, error) { return 503, nil }}
	if got := c.Run(context.Background(), s); got[0].OK || got[0].Detail != "HTTP 503" {
		t.Fatalf("5xx must fail: %+v", got[0])
	}
}

func TestGCPEmulatorControlPlaneRuntimesSkipped(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "vm"}, Services: []spec.Service{{Name: "app"}}}
	c := &Checker{Cloud: "gcp", Emulator: true}
	got := c.Run(context.Background(), s)
	if !got[0].Skipped || !got[0].OK || !strings.Contains(got[0].Detail, "control plane") {
		t.Fatalf("got %+v", got[0])
	}
}

func TestKubernetesRolloutUsesKubeconfig(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "kubernetes"}, Services: []spec.Service{{Name: "frontend"}, {Name: "cart"}}}
	var mu sync.Mutex
	var seen []string
	c := &Checker{Wait: time.Minute, Kubeconfig: "apiVersion: v1\nkind: Config\n",
		Exec: func(ctx context.Context, cmd execx.Cmd) (execx.Result, error) {
			if cmd.Name != "kubectl" {
				t.Fatalf("unexpected command %s", cmd.Name)
			}
			kc := cmd.Args[1]
			if b, err := os.ReadFile(kc); err != nil || !strings.Contains(string(b), "kind: Config") {
				t.Errorf("kubeconfig not written: %v", err)
			}
			mu.Lock()
			seen = append(seen, cmd.Args[4])
			mu.Unlock()
			if cmd.Args[4] == "deployment/cart" {
				return execx.Result{Stderr: "error: timed out waiting for the condition"}, errors.New("exit 1")
			}
			return execx.Result{}, nil
		}}
	got := c.Run(context.Background(), s)
	if !got[0].OK || got[1].OK || !strings.Contains(got[1].Detail, "exit 1") {
		t.Fatalf("got %+v", got)
	}
	slices.Sort(seen) // concurrent checks: order is not fixed
	if strings.Join(seen, ",") != "deployment/cart,deployment/frontend" {
		t.Errorf("rollout targets = %v", seen)
	}
}

func TestKubernetesDatastoreUsesStatefulSet(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "kubernetes"},
		Services:   []spec.Service{{Name: "api"}},
		Datastores: []spec.Datastore{{Name: "db", Mode: "container"}}}
	var mu sync.Mutex
	var seen []string
	c := &Checker{Cloud: "gcp", Wait: time.Minute, Kubeconfig: "kind: Config\n",
		Exec: func(ctx context.Context, cmd execx.Cmd) (execx.Result, error) {
			mu.Lock()
			seen = append(seen, cmd.Args[4])
			mu.Unlock()
			if cmd.Args[4] == "deployment/api" {
				return execx.Result{Stderr: `Error from server (NotFound): deployments.apps "api" not found`}, errors.New("exit 1")
			}
			return execx.Result{}, nil
		}}
	got := c.Run(context.Background(), s)
	if !got[0].OK || !got[1].OK {
		t.Fatalf("got %+v", got)
	}
	slices.Sort(seen)
	if strings.Join(seen, ",") != "deployment/api,statefulset/api,statefulset/db" {
		t.Errorf("rollout targets = %v", seen)
	}
}

func TestKubernetesWithoutKubeconfigSkipped(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "kubernetes"}, Services: []spec.Service{{Name: "web"}}}
	got := (&Checker{Cloud: "gcp"}).Run(context.Background(), s)
	if !got[0].Skipped {
		t.Fatalf("got %+v", got[0])
	}
}

func TestECSPathStillUsed(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "serverless-container"}, Services: []spec.Service{{Name: "api"}}}
	c := &Checker{Cluster: "shop", Region: "us-east-1", Wait: time.Second, Sleep: noSleep,
		Exec: func(ctx context.Context, cmd execx.Cmd) (execx.Result, error) {
			if cmd.Name != "aws" || cmd.Args[0] != "ecs" {
				t.Fatalf("unexpected %s %v", cmd.Name, cmd.Args)
			}
			return execx.Result{Stdout: `{"services":[{"runningCount":1,"desiredCount":1}]}`}, nil
		}}
	if got := c.Run(context.Background(), s); !got[0].OK || got[0].Running != "1/1" {
		t.Fatalf("got %+v", got[0])
	}
}

const conf = `server {
    listen 80;
    resolver 169.254.169.253 valid=10s;
    location /api/v1/ {
        set $upstream_backend backend.shop.local;
        proxy_pass http://$upstream_backend:9000;
    }
    location /docs/ {
        set $up_docs docs.shop.local; proxy_pass http://$up_docs:3000;
    }
    location = /docs { return 301 /docs/; }
    location ~ \.php$ { deny all; }
    location / { proxy_pass http://frontend:3000; }
}`

func TestRoutesFromIngressConfig(t *testing.T) {
	dir := t.TempDir()
	os.MkdirAll(filepath.Join(dir, "files", "ingress"), 0o755)
	os.WriteFile(filepath.Join(dir, "files", "ingress", "default.conf"), []byte(conf), 0o644)
	s := &spec.Spec{Services: []spec.Service{
		{Name: "ingress", Public: true, Files: []spec.File{{Path: "/etc/nginx/conf.d/default.conf"}}},
		{Name: "backend"}, {Name: "docs"}, {Name: "frontend"},
	}}
	got := Routes(s, map[string]string{"ingress": "http://lb"}, dir)
	want := map[string]string{"http://lb/": "ingress", "http://lb/api/v1/": "backend", "http://lb/docs/": "docs"}
	if len(got) != len(want) {
		t.Fatalf("routes: %+v", got)
	}
	for _, r := range got {
		if want[r.URL] != r.Service {
			t.Errorf("%s attributed to %s, want %s", r.URL, r.Service, want[r.URL])
		}
	}
}

func TestCheckClassifies(t *testing.T) {
	pages := map[string]struct {
		code int
		body string
	}{
		"http://lb/":      {200, "<title>Welcome to nginx!</title>"},
		"http://lb/api/":  {401, `{"detail":"unauthorized"}`},
		"http://lb/docs/": {404, "<center><h1>404 Not Found</h1></center><hr><center>nginx/1.29</center>"},
		"http://lb/app/":  {302, ""},
		"http://lb/err/":  {503, ""},
	}
	get := func(_ context.Context, u string) (int, string, error) { p := pages[u]; return p.code, p.body, nil }
	var rs []Route
	for u := range pages {
		rs = append(rs, Route{Service: "x", URL: u})
	}
	ok := map[string]bool{}
	for _, c := range CheckRoutes(context.Background(), rs, get) {
		ok[c.URL] = c.OK
	}
	if ok["http://lb/"] || ok["http://lb/docs/"] || ok["http://lb/err/"] || !ok["http://lb/api/"] || !ok["http://lb/app/"] {
		t.Fatalf("classification wrong: %v", ok)
	}
}

func TestPollingStopsWhenContextIsCancelled(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "aws", Runtime: "vm"}, Services: []spec.Service{{Name: "app"}}}
	c := &Checker{Wait: time.Hour, Endpoints: map[string]string{"app": "http://x"}, // real sleep, long deadline
		HTTPGet: func(ctx context.Context, url string) (int, error) { return 503, nil }}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start := time.Now()
	got := c.Run(ctx, s)
	if time.Since(start) > 3*time.Second {
		t.Fatalf("polling ignored the cancelled context (%s)", time.Since(start))
	}
	if got[0].OK {
		t.Fatalf("must not be healthy: %+v", got[0])
	}
}
