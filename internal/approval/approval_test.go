package approval

import (
	"errors"
	"io"
	"strings"
	"testing"
)

func TestVerifyDetectsChangedPlan(t *testing.T) {
	r := &Record{Fingerprint: "aaaaaaaaaaaaaaaaaaaa"}
	if err := Verify(r, "aaaaaaaaaaaaaaaaaaaa"); err != nil {
		t.Fatalf("same plan rejected: %v", err)
	}
	if err := Verify(r, "bbbbbbbbbbbbbbbbbbbb"); err == nil {
		t.Fatal("changed plan was accepted")
	}
	if err := Verify(nil, "x"); err == nil {
		t.Fatal("missing approval was accepted")
	}
	// Empty fingerprints never match, and short ones do not panic.
	if err := Verify(&Record{}, ""); err == nil {
		t.Fatal("an empty fingerprint on both sides was accepted")
	}
	if err := Verify(&Record{Fingerprint: "abc"}, "abd"); err == nil || !strings.Contains(err.Error(), "plan changed") {
		t.Fatalf("short fingerprints: %v", err)
	}
}

func TestConfirm(t *testing.T) {
	rec := Record{App: "shop", Fingerprint: "0123456789abcdef0123"}
	cases := []struct {
		name        string
		input       string
		interactive bool
		blocked     bool
		want        error
	}{
		{"yes approves", "yes\n", true, false, nil},
		{"YES approves", "  YES \n", true, false, nil},
		{"y is not enough", "y\n", true, false, ErrDeclined},
		{"empty cancels", "\n", true, false, ErrDeclined},
		{"no terminal", "yes\n", false, false, ErrNoTTY},
		{"blocked plan", "yes\n", true, true, ErrBlocked},
	}
	for _, c := range cases {
		got, err := Confirm(strings.NewReader(c.input), io.Discard, c.interactive, rec, c.blocked, "summary\n", "apply")
		if !errors.Is(err, c.want) {
			t.Errorf("%s: err = %v, want %v", c.name, err, c.want)
		}
		if c.want == nil && (got == nil || got.Approver == "") {
			t.Errorf("%s: approval record missing approver", c.name)
		}
	}
}

func TestAsk(t *testing.T) {
	rec := Record{App: "shop", Fingerprint: "0123456789abcdef0123"}
	yes := func() (bool, error) { return true, nil }
	no := func() (bool, error) { return false, nil }
	cases := []struct {
		name        string
		decide      func() (bool, error)
		interactive bool
		blocked     bool
		want        error
		asked       bool
	}{
		{"explicit yes approves", yes, true, false, nil, true},
		{"reject declines", no, true, false, ErrDeclined, true},
		{"UI error declines", func() (bool, error) { return false, errors.New("ui closed") }, true, false, nil, true},
		{"no terminal is refused before asking", yes, false, false, ErrNoTTY, false},
		{"blocked plan is refused before asking", yes, true, true, ErrBlocked, false},
	}
	for _, c := range cases {
		asked := false
		got, err := Ask(c.interactive, rec, c.blocked, func() (bool, error) { asked = true; return c.decide() })
		if asked != c.asked {
			t.Errorf("%s: asked = %v, want %v", c.name, asked, c.asked)
		}
		if c.name == "UI error declines" {
			if err == nil || got != nil {
				t.Errorf("%s: an error from the UI must not approve (got %+v, %v)", c.name, got, err)
			}
			continue
		}
		if !errors.Is(err, c.want) {
			t.Errorf("%s: err = %v, want %v", c.name, err, c.want)
		}
		if c.want == nil {
			if got == nil || got.Approver == "" || got.Method != MethodTUI || got.ApprovedAt.IsZero() || got.Fingerprint != rec.Fingerprint {
				t.Errorf("%s: approval record incomplete: %+v", c.name, got)
			}
		} else if got != nil {
			t.Errorf("%s: no record may be returned on refusal", c.name)
		}
	}
}

func TestConfirmRecordsTerminalMethod(t *testing.T) {
	got, err := Confirm(strings.NewReader("yes\n"), io.Discard, true, Record{App: "shop"}, false, "", "apply")
	if err != nil || got.Method != MethodTerminal {
		t.Fatalf("terminal approval must record method %q: %+v %v", MethodTerminal, got, err)
	}
}

func TestConfirmVerbs(t *testing.T) {
	for verb, want := range map[string]string{"apply": "apply this plan? [yes / no] ›", "destroy": "DESTROY this deployment",
		VerbRunbook: "run this runbook", VerbFault: "INJECT this demo fault"} {
		var out strings.Builder
		_, _ = Confirm(strings.NewReader("no\n"), &out, true, Record{}, false, "", verb)
		if !strings.Contains(out.String(), want) {
			t.Errorf("%s: prompt %q does not say %q", verb, out.String(), want)
		}
	}
}

func TestPromptNamesTheTarget(t *testing.T) {
	cases := map[string]string{
		Prompt("apply", "AWS"):                      "Approve and deploy to AWS? [yes / no] › ",
		Prompt("destroy", "shop on AWS"):            "DESTROY shop on AWS? [yes / no] › ",
		Prompt("apply", ""):                         "Approve and apply this plan? [yes / no] › ",
		Prompt(VerbRunbook, "ignored for runbooks"): "Approve and run this runbook? [yes / no] › ",
	}
	for got, want := range cases {
		if got != want {
			t.Errorf("prompt %q, want %q", got, want)
		}
	}
	for _, in := range []string{"y\n", "yes please\n", "\n", "no\n"} {
		if _, err := ConfirmPrompt(strings.NewReader(in), io.Discard, true, Record{}, false, "", Prompt("apply", "AWS")); !errors.Is(err, ErrDeclined) {
			t.Errorf("input %q must decline, got %v", in, err)
		}
	}
}

func TestDelegated(t *testing.T) {
	r := Record{App: "internal-lms"}
	if _, ok, _ := Delegated(r, false, true, false); ok {
		t.Fatal("no env: must not delegate")
	}
	t.Setenv(DelegatedEnv, "internal-lms|Neville authorized test rounds 1-3")
	rec, ok, err := Delegated(r, false, true, false)
	if !ok || err != nil || rec.Method != "delegated" || rec.Reference == "" {
		t.Fatalf("expected delegated approval, got %+v %v %v", rec, ok, err)
	}
	if _, _, err := Delegated(Record{App: "other"}, false, true, false); err == nil {
		t.Fatal("another app must be refused")
	}
	if _, _, err := Delegated(r, false, false, false); err == nil {
		t.Fatal("real clouds must be refused")
	}
	if _, _, err := Delegated(r, true, true, false); !errors.Is(err, ErrBlocked) {
		t.Fatal("blocked plans must be refused")
	}
	t.Setenv(DelegatedEnv, "internal-lms")
	if _, _, err := Delegated(r, false, true, false); err == nil {
		t.Fatal("missing authorization text must be refused")
	}
}

func TestDelegatedRealCloudOptIn(t *testing.T) {
	t.Setenv(DelegatedEnv, "app|test authorisation")
	r := Record{App: "app"}
	if _, _, err := Delegated(r, false, false, false); err == nil {
		t.Fatal("real cloud without opt-in must be refused")
	}
	rec, ok, err := Delegated(r, false, false, true)
	if !ok || err != nil || rec.Method != "delegated" {
		t.Fatalf("opted-in real cloud: ok=%v err=%v rec=%+v", ok, err, rec)
	}
	if _, _, err := Delegated(r, true, false, true); !errors.Is(err, ErrBlocked) {
		t.Fatal("blocked plans are never approved")
	}
}
