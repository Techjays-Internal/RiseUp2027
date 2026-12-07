package execx

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestTimeoutKillsProcessGroup(t *testing.T) {
	start := time.Now()
	// A shell that starts a child which ignores SIGTERM-free termination: the whole group must die.
	_, err := Run(context.Background(), Cmd{Name: "sh", Args: []string{"-c", "sleep 30 & sleep 30"}, Timeout: time.Second})
	if !errors.Is(err, ErrTimeout) {
		t.Fatalf("want ErrTimeout, got %v", err)
	}
	if d := time.Since(start); d > 5*time.Second {
		t.Fatalf("timeout not enforced: took %s", d)
	}
}

func TestStopperOutsideGracefulSectionCancels(t *testing.T) {
	ctx, st := NewStopper(context.Background())
	if StopperFrom(ctx) != st {
		t.Fatal("the stopper must travel in the context")
	}
	if k := st.Request(); k != StopNow || ctx.Err() == nil {
		t.Fatalf("no graceful section: want StopNow and a cancelled context, got %v %v", k, ctx.Err())
	}
}

func TestStopperGracefulThenForced(t *testing.T) {
	ctx, st := NewStopper(context.Background())
	noted := make(chan struct{}, 1)
	soft, leave := st.Graceful(func() { noted <- struct{}{} })
	defer leave()
	if k := st.Request(); k != StopGraceful {
		t.Fatalf("first request in a section must be graceful, got %v", k)
	}
	select {
	case <-soft:
	default:
		t.Fatal("graceful request must close the interrupt channel")
	}
	select {
	case <-noted:
	default:
		t.Fatal("graceful request must call the note")
	}
	if ctx.Err() != nil || !st.Stopping() {
		t.Fatal("graceful stop must not cancel the run")
	}
	if k := st.Request(); k != StopForced || ctx.Err() == nil {
		t.Fatalf("second request must force (cancel), got %v %v", k, ctx.Err())
	}
}

func TestStopperNewSectionResets(t *testing.T) {
	ctx, st := NewStopper(context.Background())
	_, leave := st.Graceful(nil)
	st.Request()
	leave()
	soft, leave2 := st.Graceful(nil)
	defer leave2()
	if k := st.Request(); k != StopGraceful || ctx.Err() != nil {
		t.Fatalf("a new section starts graceful again: %v %v", k, ctx.Err())
	}
	<-soft
}

// trapScript waits until its INT trap is installed (ready file) before the test interrupts it.
func trapScript(t *testing.T, trap string) (string, string) {
	ready := filepath.Join(t.TempDir(), "ready")
	return `trap '` + trap + `' INT; touch "` + ready + `"; while :; do sleep 0.05; done`, ready
}

func waitFile(t *testing.T, p string) {
	t.Helper()
	for i := 0; i < 200; i++ {
		if _, err := os.Stat(p); err == nil {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal("command did not start")
}

func TestInterruptStopsGracefully(t *testing.T) {
	script, ready := trapScript(t, `echo finishing in-flight; exit 3`)
	intr := make(chan struct{})
	go func() { waitFile(t, ready); close(intr) }()
	res, err := Run(context.Background(), Cmd{Name: "sh", Args: []string{"-c", script}, Timeout: 20 * time.Second, Interrupt: intr})
	if !errors.Is(err, ErrInterrupted) {
		t.Fatalf("want ErrInterrupted, got %v", err)
	}
	if !strings.Contains(res.Stdout, "finishing in-flight") || res.ExitCode != 3 {
		t.Fatalf("the command must run its own interrupt handling: %+v", res)
	}
}

func TestInterruptThenCancelKills(t *testing.T) {
	script, ready := trapScript(t, ``) // ignores SIGINT
	ctx, cancel := context.WithCancel(context.Background())
	intr := make(chan struct{})
	go func() {
		waitFile(t, ready)
		close(intr)
		time.Sleep(200 * time.Millisecond)
		cancel() // the second, forced stop
	}()
	start := time.Now()
	_, err := Run(ctx, Cmd{Name: "sh", Args: []string{"-c", script}, Timeout: 30 * time.Second, Interrupt: intr})
	if !errors.Is(err, ErrTimeout) || time.Since(start) > 10*time.Second {
		t.Fatalf("a forced stop must kill the process group: %v after %s", err, time.Since(start))
	}
}
