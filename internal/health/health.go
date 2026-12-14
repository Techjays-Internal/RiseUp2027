// Package health verifies a deployment after apply, per runtime:
//   - ECS (aws serverless-container): every service reaches its desired running count;
//     public services answer their health path on the host port Floci publishes.
//   - Kubernetes (EKS/GKE): `kubectl rollout status` for each workload, using the
//     `kubeconfig` root output.
//   - Cloud Run, VMs and HTTP functions: the service's entry in the `endpoints` root
//     output answers (HTTP below 500, or a TCP connection for host:port endpoints).
//   - Runtimes the local emulator runs as control plane only (GCP VMs and functions) and
//     services without an endpoint are reported as skipped, with the reason.
//
// Routes and CheckRoutes (routes.go) then check the application end to end through its
// public entry points and the paths its ingress proxies.
package health

import (
	"context"
	"fmt"
	"net"
	"net/http"
	"os"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

type Check struct {
	Service string `json:"service"`
	Runtime string `json:"runtime,omitempty"`
	Running string `json:"running"`
	URL     string `json:"url,omitempty"`
	HTTP    int    `json:"http_status,omitempty"`
	OK      bool   `json:"ok"`
	Skipped bool   `json:"skipped,omitempty"` // not verifiable on this target; counts as OK
	Detail  string `json:"detail,omitempty"`
	Via     string `json:"via,omitempty"` // route checks: the public service the request went through
	// Unreachable: the check could not reach the endpoint from the operator's machine because its
	// IP is not in the stack's operator_cidrs (set by triage). Not a service fault: it counts
	// neither as healthy nor as unhealthy.
	Unreachable bool `json:"unreachable,omitempty"`
}

// Runner executes external commands; replaceable in tests.
type Runner func(ctx context.Context, c execx.Cmd) (execx.Result, error)

// Getter performs an HTTP GET and returns the status code; replaceable in tests.
type Getter func(ctx context.Context, url string) (int, error)

type Checker struct {
	Cluster string
	Env     []string // cloud endpoints/credentials for the target
	Region  string
	Wait    time.Duration

	Cloud      string            // aws | gcp (default aws)
	Emulator   bool              // GCP emulator: VMs and functions are control plane only
	Endpoints  map[string]string // root output "endpoints": service => URL or host:port
	Kubeconfig string            // root output "kubeconfig" (Kubernetes runtimes)

	Exec    Runner
	HTTPGet Getter
	Sleep   func(time.Duration)
}

func (c *Checker) run(ctx context.Context, cmd execx.Cmd) (execx.Result, error) {
	if c.Exec != nil {
		return c.Exec(ctx, cmd)
	}
	return execx.Run(ctx, cmd)
}

func (c *Checker) get(ctx context.Context, url string) (int, error) {
	if c.HTTPGet != nil {
		return c.HTTPGet(ctx, url)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
	if err != nil {
		return 0, err
	}
	resp, err := (&http.Client{Timeout: 5 * time.Second}).Do(req)
	if err != nil {
		return 0, err
	}
	_ = resp.Body.Close() // body not read; only the status matters
	return resp.StatusCode, nil
}

// pollInterval is the wait between two probes of a service that is not healthy yet.
const pollInterval = 5 * time.Second

// sleep waits d between probes. It reports false (stop polling) once ctx is done, so Ctrl+C or a
// cancelled verify does not wait out the deadline.
func (c *Checker) sleep(ctx context.Context, d time.Duration) bool {
	if c.Sleep != nil {
		c.Sleep(d)
		return ctx.Err() == nil
	}
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return false
	case <-t.C:
		return true
	}
}

func (c *Checker) cloud() string {
	if c.Cloud == "" {
		return "aws"
	}
	return c.Cloud
}

func (c *Checker) aws(ctx context.Context, out any, args ...string) error {
	return execx.AWSJSON(ctx, execx.AWSCmd{Region: c.Region, Env: config.AWSCLIRetryEnv(c.Env), Timeout: time.Minute, JSON: true, Run: c.run}, out, args...)
}

type target struct {
	name    string
	runtime string
	svc     spec.Service
	public  bool
	store   bool // container datastore: a StatefulSet on Kubernetes
}

// Run checks every service (application services and container-mode datastores).
func (c *Checker) Run(ctx context.Context, s *spec.Spec) []Check {
	var ts []target
	for _, sv := range s.Services {
		ts = append(ts, target{name: sv.Name, runtime: s.EffectiveRuntime(sv), svc: sv, public: sv.Public})
	}
	for _, d := range s.Datastores {
		if d.Mode == "container" {
			ts = append(ts, target{name: d.Name, runtime: s.Target.Runtime, store: true})
		}
	}
	deadline := time.Now().Add(c.Wait)
	kubeconfig, cleanup := c.kubeconfigFile()
	defer cleanup()
	// Check every service concurrently; each has the same overall deadline.
	checks := make([]Check, len(ts))
	var wg sync.WaitGroup
	for i, t := range ts {
		wg.Add(1)
		go func(i int, t target) {
			defer wg.Done()
			checks[i] = c.check(ctx, t, kubeconfig, deadline)
		}(i, t)
	}
	wg.Wait()
	return checks
}

func (c *Checker) check(ctx context.Context, t target, kubeconfig string, deadline time.Time) Check {
	{
		var ch Check
		switch {
		case t.runtime == "kubernetes":
			ch = c.kubernetes(ctx, t, kubeconfig, deadline)
		case t.runtime == "serverless-container" && c.cloud() == "aws":
			ch = c.ecs(ctx, t, deadline)
		case c.cloud() == "gcp" && c.Emulator && (t.runtime == "vm" || t.runtime == "function"):
			ch = Check{Service: t.name, Skipped: true, OK: true,
				Detail: "the GCP emulator runs Compute Engine and Cloud Functions as control plane only"}
		default:
			ch = c.endpoint(ctx, t, deadline)
		}
		ch.Runtime = t.runtime
		return ch
	}
}

// ---- Kubernetes

func (c *Checker) kubeconfigFile() (string, func()) {
	if strings.TrimSpace(c.Kubeconfig) == "" {
		return "", func() {}
	}
	f, err := os.CreateTemp("", "infra-pilot-kubeconfig-*")
	if err != nil {
		return "", func() {}
	}
	_, werr := f.WriteString(c.Kubeconfig) // CreateTemp creates the file 0600
	if cerr := f.Close(); werr != nil || cerr != nil {
		_ = os.Remove(f.Name()) // never use a truncated kubeconfig
		return "", func() {}
	}
	return f.Name(), func() { _ = os.Remove(f.Name()) }
}

func (c *Checker) kubernetes(ctx context.Context, t target, kubeconfig string, deadline time.Time) Check {
	ch := Check{Service: t.name}
	if kubeconfig == "" {
		ch.Skipped, ch.OK, ch.Detail = true, true, "no kubeconfig output to reach the cluster"
		return ch
	}
	remaining := time.Until(deadline)
	if remaining < 30*time.Second {
		remaining = 30 * time.Second
	}
	// Datastores run as StatefulSets, services as Deployments; fall back to the other kind if absent.
	kinds := []string{"deployment", "statefulset"}
	if t.store {
		kinds = []string{"statefulset", "deployment"}
	}
	var res execx.Result
	var err error
	for _, kind := range kinds {
		res, err = c.run(ctx, execx.Cmd{Name: "kubectl", Args: []string{"--kubeconfig", kubeconfig, "rollout", "status",
			kind + "/" + t.name, "--timeout", fmt.Sprintf("%ds", int(remaining.Seconds()))}, Timeout: remaining + 30*time.Second})
		if err == nil || !strings.Contains(res.Stderr, "NotFound") && !strings.Contains(res.Stderr, "not found") {
			break
		}
	}
	if err != nil {
		ch.Detail = lastLine(res.Stderr + res.Stdout + err.Error())
		return ch
	}
	ch.Running, ch.OK = "rolled out", true
	if t.public {
		if ep := c.Endpoints[t.name]; ep != "" {
			hc := c.endpoint(ctx, t, deadline)
			ch.URL, ch.HTTP, ch.OK, ch.Detail = hc.URL, hc.HTTP, hc.OK, hc.Detail
		}
	}
	return ch
}

// ---- Endpoint checks (Cloud Run, VMs, HTTP functions, Kubernetes ingress)

func (c *Checker) endpoint(ctx context.Context, t target, deadline time.Time) Check {
	ch := Check{Service: t.name}
	ep := strings.TrimSpace(c.Endpoints[t.name])
	if ep == "" {
		ch.Skipped, ch.OK, ch.Detail = true, true, "no endpoint output for this service"
		return ch
	}
	if !strings.Contains(ep, "://") {
		return c.tcp(ctx, ch, ep, deadline)
	}
	url := ep
	if t.svc.HealthPath != "" && t.svc.HealthPath != "/" && !strings.HasSuffix(strings.TrimRight(ep, "/"), t.svc.HealthPath) {
		url = strings.TrimRight(ep, "/") + t.svc.HealthPath
	}
	ch.URL = url
	for {
		code, err := c.get(ctx, url)
		ch.HTTP = code
		switch {
		case err != nil:
			ch.Detail = err.Error()
		case code < 500:
			// Below 500 means the service is up and routing (a 404/405 from an API route is still alive).
			ch.OK, ch.Running, ch.Detail = true, "responding", ""
			return ch
		default:
			ch.Detail = fmt.Sprintf("HTTP %d", code)
		}
		if time.Now().After(deadline) || !c.sleep(ctx, pollInterval) {
			return ch
		}
	}
}

func (c *Checker) tcp(ctx context.Context, ch Check, hostport string, deadline time.Time) Check {
	ch.URL = "tcp://" + hostport
	for {
		conn, err := net.DialTimeout("tcp", hostport, 5*time.Second)
		if err == nil {
			_ = conn.Close() // reachability probe only
			ch.OK, ch.Running, ch.Detail = true, "accepting connections", ""
			return ch
		}
		ch.Detail = err.Error()
		if time.Now().After(deadline) || !c.sleep(ctx, pollInterval) {
			return ch
		}
	}
}

// ---- ECS (AWS serverless-container)

func (c *Checker) ecs(ctx context.Context, t target, deadline time.Time) Check {
	ch := Check{Service: t.name}
	for {
		var out struct {
			Services []struct {
				Running int `json:"runningCount"`
				Desired int `json:"desiredCount"`
			} `json:"services"`
		}
		err := c.aws(ctx, &out, "ecs", "describe-services", "--cluster", c.Cluster, "--services", t.name)
		if err == nil && len(out.Services) == 1 {
			ch.Running = fmt.Sprintf("%d/%d", out.Services[0].Running, out.Services[0].Desired)
			ch.OK = out.Services[0].Running >= out.Services[0].Desired && out.Services[0].Desired > 0
		} else if err != nil {
			ch.Detail = err.Error()
		}
		if ch.OK || time.Now().After(deadline) || !c.sleep(ctx, pollInterval) {
			break
		}
	}
	if t.public && ch.OK {
		c.ecsHTTP(ctx, &ch, t.svc, deadline)
	}
	return ch
}

// ecsHTTP calls the health path: through the load balancer endpoint on a real account, or the
// host port Floci published for the task on the emulator.
func (c *Checker) ecsHTTP(ctx context.Context, ch *Check, sv spec.Service, deadline time.Time) {
	ch.OK = false
	for {
		var err error
		if base := strings.TrimRight(c.Endpoints[sv.Name], "/"); !c.Emulator && base != "" {
			// Real cloud: the public service is reached through its load balancer (root output endpoints).
			ch.URL = base + sv.HealthPath
		} else {
			var port int
			if port, err = c.hostPort(ctx, sv); err == nil {
				ch.URL = fmt.Sprintf("http://127.0.0.1:%d%s", port, sv.HealthPath)
			}
		}
		if err == nil {
			code, herr := c.get(ctx, ch.URL)
			if herr == nil {
				ch.HTTP = code
				switch {
				case code < 400:
					ch.OK, ch.Detail = true, ""
					return
				case code < 500:
					// The service is up and answering; only the health path is not a real route.
					ch.OK, ch.Detail = true, fmt.Sprintf("responding, but %s returns HTTP %d: set health_path to a real route", sv.HealthPath, code)
					return
				}
				ch.Detail = "unhealthy HTTP status"
			} else {
				ch.Detail = herr.Error()
			}
		} else {
			ch.Detail = err.Error()
		}
		if time.Now().After(deadline) || !c.sleep(ctx, pollInterval) {
			return
		}
	}
}

func (c *Checker) hostPort(ctx context.Context, sv spec.Service) (int, error) {
	var tasks struct {
		TaskArns []string `json:"taskArns"`
	}
	if err := c.aws(ctx, &tasks, "ecs", "list-tasks", "--cluster", c.Cluster, "--service-name", sv.Name, "--desired-status", "RUNNING"); err != nil {
		return 0, err
	}
	if len(tasks.TaskArns) == 0 {
		return 0, fmt.Errorf("no running task")
	}
	var desc struct {
		Tasks []struct {
			Containers []struct {
				NetworkBindings []struct {
					ContainerPort int `json:"containerPort"`
					HostPort      int `json:"hostPort"`
				} `json:"networkBindings"`
			} `json:"containers"`
		} `json:"tasks"`
	}
	if err := c.aws(ctx, &desc, "ecs", "describe-tasks", "--cluster", c.Cluster, "--tasks", tasks.TaskArns[0]); err != nil {
		return 0, err
	}
	for _, t := range desc.Tasks {
		for _, ct := range t.Containers {
			for _, b := range ct.NetworkBindings {
				if b.ContainerPort == sv.Port && b.HostPort > 0 {
					return b.HostPort, nil
				}
			}
		}
	}
	return 0, fmt.Errorf("port %d is not published to the host", sv.Port)
}

func lastLine(s string) string {
	lines := strings.Split(strings.TrimSpace(s), "\n")
	return strings.TrimSpace(lines[len(lines)-1])
}
