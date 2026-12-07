package pipeline

import (
	"net"
	"os"
	"os/exec"
	"path/filepath"
	"testing"
	"time"

	"infra-pilot/internal/spec"
)

func TestPlanOnlyPublicKubernetesLocalEndpoints(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Cloud: "gcp", Runtime: "kubernetes"}, Services: []spec.Service{
		{Name: "ingress", Port: 8080, Public: true},
		{Name: "backend", Port: 9000},
		{Name: "web", Port: 3000, Public: true, Runtime: "serverless-container"},
		{Name: "lb", Port: 80, Public: true},
	}}
	got := planForwards(s, map[string]string{"ingress": "http://localhost:8090", "backend": "http://localhost:9000",
		"web": "http://localhost:3000", "lb": "http://34.1.2.3"})
	if len(got) != 1 || got[0].Service != "ingress" || got[0].LocalPort != 8090 || got[0].RemotePort != 8080 {
		t.Fatalf("got %+v", got)
	}
}

func TestStartRefusesBusyPortAndStopIsSafe(t *testing.T) {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	port := l.Addr().(*net.TCPAddr).Port
	dir := t.TempDir()
	err = superviseForwards(dir, "kind: Config\n", []forward{{Service: "x", Namespace: "default", LocalPort: port, RemotePort: 80}}, time.Second)
	if err == nil {
		t.Fatal("expected busy-port error")
	}
	if fi, err := os.Stat(filepath.Join(dir, "kubeconfig")); err != nil || fi.Mode().Perm() != 0o600 {
		t.Errorf("kubeconfig must be written 0600: %v", err)
	}
	stopForwardSupervisors(dir) // no pid file: no-op
	if err := superviseForwards(dir, "", []forward{{Service: "x", LocalPort: 1}}, time.Second); err == nil {
		t.Error("missing kubeconfig must be an error")
	}
}

func TestForwardLoopPassesValuesAsArguments(t *testing.T) {
	bin := t.TempDir()
	out := filepath.Join(bin, "args")
	// Fake kubectl: record its arguments, then stop the supervising loop.
	fake := "#!/bin/sh\nprintf '%s\\n' \"$@\" > " + out + "\nkill $PPID\n"
	if err := os.WriteFile(filepath.Join(bin, "kubectl"), []byte(fake), 0o700); err != nil {
		t.Fatal(err)
	}
	cmd := exec.Command("/bin/bash", "-c", forwardLoop, "infra-pilot-forward", "/tmp/k c", "default", "svc/web;touch x", "8080:80")
	cmd.Env = append(os.Environ(), "PATH="+bin+":/usr/bin:/bin")
	_ = cmd.Run()
	b, err := os.ReadFile(out)
	if err != nil {
		t.Fatal(err)
	}
	want := "--kubeconfig\n/tmp/k c\n-n\ndefault\nport-forward\n--address\n127.0.0.1\nsvc/web;touch x\n8080:80\n"
	if string(b) != want {
		t.Errorf("args = %q, want %q", b, want)
	}
}
