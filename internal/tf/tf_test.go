package tf

import (
	"strings"
	"testing"
)

const lockOutput = `
Error: Error acquiring the state lock

Error message: operation error S3: PutObject, https response error StatusCode: 412, RequestID: X, api error PreconditionFailed: At least one of the pre-conditions you specified did not hold
Lock Info:
  ID:        6f0c3c2e-1b7a-4b0e-9d55-0d1e2f3a4b5c
  Path:      infra-pilot-state/static-site/terraform.tfstate
  Operation: OperationTypeApply
  Who:       user@host.example
  Version:   1.10.5
  Created:   2026-12-04 06:07:12.345678 +0000 UTC
  Info:      

Terraform acquires a state lock to protect the state from being written
by multiple users at the same time.
`

func TestParseLock(t *testing.T) {
	info, ok := ParseLock(lockOutput)
	if !ok {
		t.Fatal("lock error not recognised")
	}
	want := LockInfo{ID: "6f0c3c2e-1b7a-4b0e-9d55-0d1e2f3a4b5c", Path: "infra-pilot-state/static-site/terraform.tfstate", Operation: "OperationTypeApply",
		Who: "user@host.example", Version: "1.10.5", Created: "2026-12-04 06:07:12.345678 +0000 UTC"}
	if info != want {
		t.Fatalf("got %+v\nwant %+v", info, want)
	}
	// Boxed diagnostics (│ prefixes) parse the same way.
	boxed := strings.ReplaceAll(lockOutput, "\n  ", "\n│   ")
	if b, ok := ParseLock(boxed); !ok || b.ID != want.ID || b.Who != want.Who {
		t.Fatalf("boxed output: %+v %v", b, ok)
	}
	for _, out := range []string{"Error: Invalid provider configuration", "Error acquiring the state lock\n(no lock info)"} {
		if _, ok := ParseLock(out); ok {
			t.Errorf("not a usable lock error: %q", out)
		}
	}
}

func TestLocalWho(t *testing.T) {
	if w := LocalWho(); !strings.Contains(w, "@") || strings.HasPrefix(w, "@") {
		t.Fatalf("LocalWho = %q, want user@host", w)
	}
}
