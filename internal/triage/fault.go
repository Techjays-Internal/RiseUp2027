package triage

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/fsutil"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/trace"
)

// Fault is one demo fault injection (`infra-pilot fault`): it breaks a dev deployment in a known
// way, after the same approval as a deploy, to demonstrate triage. Everything that touches the
// outside world is injected.
type Fault struct {
	App      string
	Spec     *spec.Spec
	Scenario *runbook.Scenario
	// Service is the service asked for (--service); empty picks the only fitting one.
	Service string
	RunsDir string    // .infra-pilot/runs/<app>
	UI      io.Writer // concise lines for the engineer
	// Live opens the deployment's live context and returns the runbook runner (its Log is set
	// to the fault's actions.log) and a function that releases it.
	Live func(ctx context.Context) (runbook.Exec, func(), error)
	// Approve obtains the approval of the fault (a typed yes or an explicit delegation).
	Approve func(ctx context.Context, base approval.Record, summary string) (*approval.Record, error)
	Now     func() time.Time
}

// InjectFault picks the service (dev only, matching runtime), asks for approval bound to the
// exact step, records approval.json, injects the fault and writes result.json in
// .infra-pilot/runs/<app>/fault-<timestamp>/.
func InjectFault(ctx context.Context, f Fault) error {
	sc, s := f.Scenario, f.Spec
	svc, err := faultService(s, sc, f.Service)
	if err != nil {
		return err
	}
	ui := f.UI
	if ui == nil {
		ui = io.Discard
	}
	fmt.Fprintf(ui, "\n  DEMO FAULT %s on %s/%s (dev)\n", sc.Name, f.App, svc)
	exec, release, err := f.Live(ctx)
	if err != nil {
		return err
	}
	defer release()
	now := time.Now
	if f.Now != nil {
		now = f.Now
	}
	id, dir, err := faultRunDir(f.RunsDir, now())
	if err != nil {
		return err
	}
	trace.From(ctx).Open(dir, id, "fault")
	alog, err := os.OpenFile(filepath.Join(dir, "actions.log"), os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600) // #nosec G304 -- fault run directory created above
	if err != nil {
		return err
	}
	defer alog.Close()
	ex := &exec
	ex.Log = alog
	steps, err := runbook.PrepareFault(ctx, ex, sc, svc)
	if err != nil {
		return fmt.Errorf("fault %s cannot run: %w", sc.Name, err)
	}
	h := sha256.Sum256([]byte(sc.Name + "\n" + svc + "\n" + steps[0].Description))
	fp := hex.EncodeToString(h[:])
	base := approval.Record{RunID: id, App: f.App, Environment: s.Environment, Fingerprint: fp, Recommendation: "demo fault " + sc.Name}
	summary := fmt.Sprintf("\n  Will do     %s\n  Heal with   infra-pilot triage %s  (expected runbook: %s)\n", steps[0].Description, f.App, sc.Heals)
	rec, err := f.Approve(ctx, base, summary)
	if err == nil {
		err = approval.Verify(rec, fp)
	}
	if err != nil {
		return fmt.Errorf("fault not injected: %w", err)
	}
	// approval.json is the audit trail of who approved the fault: no injection without it.
	if err := approval.Save(filepath.Join(dir, "approval.json"), rec); err != nil {
		return fmt.Errorf("fault not injected: approval record could not be written: %w", err)
	}
	trace.From(ctx).Approval(rec.Method, rec.Approver, "approved", rec.Reference)
	res, err := runbook.Execute(ctx, ex, steps)
	if werr := writeFaultResult(dir, map[string]any{"scenario": sc.Name, "service": svc, "approval": rec, "steps": res}); werr != nil {
		fmt.Fprintf(ui, "  warning: could not save the fault record (rollback history reads it): %v\n", werr)
	}
	if err != nil {
		return err
	}
	if len(res) == 0 || res[0].Status == "unchanged" {
		return errors.New("nothing changed: the service is already in the fault state")
	}
	fmt.Fprintf(ui, "\n  ⚡ %s: %s\n  Next: infra-pilot triage %s\n  Record: %s\n", sc.Name, res[0].Detail, f.App, dir)
	return nil
}

// faultService picks the service to break and enforces the demo-only rules (dev, matching runtime).
func faultService(s *spec.Spec, sc *runbook.Scenario, service string) (string, error) {
	if s.Environment != "dev" {
		return "", fmt.Errorf("fault injection is a demo tool and only runs in the dev environment (%s is %q)", s.App, s.Environment)
	}
	if strings.HasPrefix(sc.Name, "ecs-") && s.Target.Cloud != "aws" {
		return "", fmt.Errorf("scenario %s needs an AWS deployment", sc.Name)
	}
	var candidates, fitting []string
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) == sc.Runtime {
			candidates = append(candidates, sv.Name)
			if sc.Fits(sv.Name) {
				fitting = append(fitting, sv.Name)
			}
		}
	}
	switch {
	case service != "" && !slices.Contains(candidates, service):
		return "", fmt.Errorf("service %q is not a %s service of %s (candidates: %s)", service, sc.Runtime, s.App, strings.Join(candidates, ", "))
	case service != "":
		return service, nil
	case len(fitting) == 1 && len(candidates) > 1:
		// e.g. model-down on the LLM stack: only the model server service fits (12 Dec live drill).
		return fitting[0], nil
	case len(candidates) == 1:
		return candidates[0], nil
	case len(candidates) == 0:
		return "", fmt.Errorf("%s has no %s service for scenario %s", s.App, sc.Runtime, sc.Name)
	}
	return "", fmt.Errorf("%s has several %s services: choose one with --service (%s)", s.App, sc.Runtime, strings.Join(candidates, ", "))
}

// faultRunDir creates the owner-only run directory of a demo fault. Two faults started in the same
// second get their own directories (fault-<ts>-2, ...).
func faultRunDir(runsDir string, now time.Time) (id, dir string, err error) {
	id, err = fsutil.MkdirUnique(runsDir, "fault-"+now.UTC().Format("20060102T150405Z"), 0o700)
	if err != nil {
		return "", "", err
	}
	return id, filepath.Join(runsDir, id), nil
}

// writeFaultResult writes the fault's result.json atomically and owner-only.
func writeFaultResult(dir string, v any) error {
	b, err := json.MarshalIndent(v, "", "  ")
	if err != nil {
		return err
	}
	return fsutil.WriteAtomic(filepath.Join(dir, "result.json"), b, 0o600)
}
