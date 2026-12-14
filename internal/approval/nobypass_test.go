package approval_test

import (
	"bytes"
	"errors"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
)

// No bypass: with the shipped configurations (approval.delegations: [], auto-approval off),
// INFRA_PILOT_DELEGATED_APPROVAL set in the environment (valid format, expiry and reason) does
// not approve a runbook, a fault, an apply or a destroy, on either target (the emulator config
// included) and in no environment. Only a typed "yes" at a real terminal approves.
func TestDelegatedEnvWithShippedConfigsApprovesNothing(t *testing.T) {
	base := approval.Record{RunID: "triage-1", App: "shop", Fingerprint: strings.Repeat("a", 64)}
	for _, name := range []string{"infra-pilot.yaml", "infra-pilot.aws.yaml"} {
		cfg, err := config.Load(filepath.Join("..", "..", name))
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if len(cfg.Approval.Delegations) != 0 || cfg.Runbooks.AutoApproveSafeInDev {
			t.Fatalf("%s must ship with delegations: [] and auto-approval off", name)
		}
		emulator := cfg.Targets.AWS.Emulator
		t.Setenv(approval.DelegatedEnv, "shop|"+time.Now().Add(time.Hour).UTC().Format(time.RFC3339)+"|someone set the variable")
		for _, verb := range []string{approval.ActionRunbook, approval.ActionFault, approval.ActionApply, approval.ActionDestroy} {
			for _, env := range []string{"dev", "staging", "prod"} {
				q := approval.DelegationRequest{Verb: verb, Environment: env, Emulator: emulator,
					Grants: cfg.Approval.Delegations, Policy: &cfg.ApprovalPolicy}
				rec, ok, err := approval.Delegated(base, q)
				if !ok || err == nil || rec != nil {
					t.Errorf("%s (emulator=%v) %s in %s: the variable must be refused, got rec=%+v ok=%v err=%v", name, emulator, verb, env, rec, ok, err)
				}
			}
		}
		// The automatic path for safe runbooks has no grant either.
		if g, err := approval.ActiveGrant(cfg.Approval.Delegations, &cfg.ApprovalPolicy, approval.ActionAutoRunbook, "shop", "dev", time.Now()); err == nil {
			t.Errorf("%s: no auto-runbook grant may be active, got %+v", name, g)
		}
		// A typed yes is still what approves (and only at a real terminal).
		if _, err := approval.Confirm(strings.NewReader("yes\n"), &bytes.Buffer{}, false, base, false, "", "run"); !errors.Is(err, approval.ErrNoTTY) {
			t.Errorf("%s: yes without a terminal must be refused, got %v", name, err)
		}
		rec, err := approval.Confirm(strings.NewReader("yes\n"), &bytes.Buffer{}, true, base, false, "", "run")
		if err != nil || rec.Method != approval.MethodTerminal || !approval.IsHuman(rec) {
			t.Errorf("%s: typed yes must approve as a human: %+v %v", name, rec, err)
		}
	}
}
