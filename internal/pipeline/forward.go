package pipeline

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"net"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"syscall"
	"time"

	"infra-pilot/internal/spec"
)

// Port forwards give public Kubernetes services a stable local URL on the emulator.
//
// floci-gcp runs GKE as a k3s container whose Services are not reachable from the host, so the
// root output `endpoints` names a fixed local URL (e.g. http://localhost:8090) and infra-pilot keeps
// a supervised `kubectl port-forward svc/<service>` behind it. The supervisor restarts the
// forward when the pod behind it is replaced (a forward is bound to one pod). Its process group
// id is recorded so a later deploy, `infra-pilot open` or a destroy can stop it.

// forwardDir holds the port-forward record and kubeconfig (git-ignored runtime state).
func (p *P) forwardDir() string { return filepath.Join(p.Cfg.Root, ".infra-pilot", "forward", p.App) }

// startForwards gives public Kubernetes services on the emulator their stable local URL
// (root output `endpoints`), before health checks use that same URL.
func (p *P) startForwards(s *spec.Spec, outs map[string]json.RawMessage) ([]forward, error) {
	hc := p.healthChecker(s, outs, 0)
	fs := planForwards(s, hc.Endpoints)
	if len(fs) == 0 {
		return nil, nil
	}
	if err := superviseForwards(p.forwardDir(), hc.Kubeconfig, fs, 90*time.Second); err != nil {
		return nil, fmt.Errorf("port-forward: %w", err)
	}
	for _, f := range fs {
		fmt.Fprintf(p.Out, "    forwarding %s -> service %s:%d (stop: infra-pilot destroy, restart: infra-pilot open)\n", f.URL, f.Service, f.RemotePort)
	}
	return fs, nil
}

// Open (re)starts the local forwards for a deployed application and returns its public URLs.
func (p *P) Open(ctx context.Context, s *spec.Spec) ([]string, error) {
	outs, err := p.tf(nil).Output(ctx)
	if err != nil {
		return nil, err
	}
	fs, err := p.startForwards(s, outs)
	if err != nil {
		return nil, err
	}
	var urls []string
	for _, f := range fs {
		urls = append(urls, f.URL)
	}
	if len(urls) == 0 {
		for _, sv := range publicServices(s) {
			if u := p.healthChecker(s, outs, 0).Endpoints[sv]; u != "" {
				urls = append(urls, u)
			}
		}
	}
	if len(urls) == 0 {
		return nil, errors.New("no public endpoint in the root output `endpoints` (is the application deployed?)")
	}
	return urls, nil
}

// StopForwards stops the local forwards of the application (after destroy).
func (p *P) StopForwards() { stopForwardSupervisors(p.forwardDir()) }

// forward maps a local port to a Kubernetes Service port.
type forward struct {
	Service    string
	Namespace  string
	LocalPort  int
	RemotePort int
	URL        string
}

// planForwards returns the forwards needed: public Kubernetes services whose endpoint is a local URL.
func planForwards(s *spec.Spec, endpoints map[string]string) []forward {
	var out []forward
	for _, sv := range s.Services {
		if !sv.Public || sv.Port == 0 || s.EffectiveRuntime(sv) != "kubernetes" {
			continue
		}
		if port, ok := localPort(endpoints[sv.Name]); ok {
			out = append(out, forward{Service: sv.Name, Namespace: "default", LocalPort: port, RemotePort: sv.Port, URL: endpoints[sv.Name]})
		}
	}
	return out
}

func localPort(ep string) (int, bool) {
	u, err := url.Parse(strings.TrimSpace(ep))
	if err != nil || u.Port() == "" || !slices.Contains([]string{"localhost", "127.0.0.1"}, u.Hostname()) {
		return 0, false
	}
	p, err := strconv.Atoi(u.Port())
	return p, err == nil
}

const forwardPIDFile = "portforward.pid"

// forwardLoop restarts kubectl port-forward when it exits ($1 kubeconfig, $2 namespace, $3 svc/<name>, $4 local:remote).
const forwardLoop = `while true; do kubectl --kubeconfig "$1" -n "$2" port-forward --address 127.0.0.1 "$3" "$4"; sleep 2; done`

// superviseForwards stops any forwards recorded in dir, then starts one supervisor per forward and waits
// until each local port accepts connections (or the wait expires; the supervisor keeps retrying).
func superviseForwards(dir, kubeconfig string, fs []forward, wait time.Duration) error {
	stopped := stopForwardSupervisors(dir)
	if len(fs) == 0 {
		return nil
	}
	if strings.TrimSpace(kubeconfig) == "" {
		return errors.New("no kubeconfig output: cannot reach the cluster")
	}
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	kc := filepath.Join(dir, "kubeconfig")
	if err := os.WriteFile(kc, []byte(kubeconfig), 0o600); err != nil {
		return err
	}
	log, err := os.OpenFile(filepath.Join(dir, "portforward.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600) // #nosec G304 -- forward state directory of the app (owner-only)
	if err != nil {
		return err
	}
	defer log.Close()
	var pids []string
	for _, f := range fs {
		for i := 0; stopped && portBusy(f.LocalPort) && i < 10; i++ {
			time.Sleep(500 * time.Millisecond) // a forward just stopped may still hold the port
		}
		if portBusy(f.LocalPort) {
			return fmt.Errorf("local port %d (service %s) is already in use by another process", f.LocalPort, f.Service)
		}
		// Values are passed as positional parameters, never interpolated into the script text.
		cmd := exec.Command("/bin/bash", "-c", forwardLoop, "infra-pilot-forward", // #nosec G204 -- fixed script; kubeconfig path, namespace, service and ports are bash positional arguments, not shell text
			kc, f.Namespace, "svc/"+f.Service, fmt.Sprintf("%d:%d", f.LocalPort, f.RemotePort))
		cmd.Stdout, cmd.Stderr = log, log
		cmd.SysProcAttr = &syscall.SysProcAttr{Setpgid: true}
		if err := cmd.Start(); err != nil {
			return err
		}
		pids = append(pids, strconv.Itoa(cmd.Process.Pid))
		go cmd.Wait() // reap if it exits while infra-pilot still runs
	}
	if err := os.WriteFile(filepath.Join(dir, forwardPIDFile), []byte(strings.Join(pids, "\n")+"\n"), 0o600); err != nil {
		return err
	}
	deadline := time.Now().Add(wait)
	for _, f := range fs {
		for !portBusy(f.LocalPort) && time.Now().Before(deadline) {
			time.Sleep(500 * time.Millisecond)
		}
	}
	return nil
}

// stopForwardSupervisors kills the recorded forward supervisors (whole process groups) and removes the record.
// It reports whether anything was recorded.
func stopForwardSupervisors(dir string) bool {
	b, err := os.ReadFile(filepath.Join(dir, forwardPIDFile)) // #nosec G304 -- forward state directory of the app
	if err != nil {
		return false
	}
	for _, f := range strings.Fields(string(b)) {
		if pid, err := strconv.Atoi(f); err == nil && pid > 1 {
			_ = syscall.Kill(-pid, syscall.SIGTERM)
		}
	}
	_ = os.Remove(filepath.Join(dir, forwardPIDFile))
	_ = os.Remove(filepath.Join(dir, "kubeconfig"))
	return true
}

func portBusy(port int) bool {
	c, err := net.DialTimeout("tcp", fmt.Sprintf("127.0.0.1:%d", port), 300*time.Millisecond)
	if err != nil {
		return false
	}
	_ = c.Close()
	return true
}
