package eval

import (
	"path/filepath"
	"strings"
	"testing"
)

func TestReportRoundTripAndCompare(t *testing.T) {
	prev := &Report{Version: "a", Mode: ModeOffline, Provider: "fake"}
	bad := goodResult(ModeOffline)
	bad.Terraform = TerraformResult{Error: "still fails", RepairRounds: 2}
	Judge(voting, &bad)
	prev.Cases = []Result{bad}
	prev.Aggregate = Summarise(prev.Cases)
	dir := t.TempDir()
	js, md, err := prev.Write(filepath.Join(dir, "prev"))
	if err != nil {
		t.Fatal(err)
	}
	loaded, err := LoadReport(js)
	if err != nil || len(loaded.Cases) != 1 || loaded.Cases[0].Passed {
		t.Fatalf("loaded %+v, %v", loaded, err)
	}
	if !strings.HasSuffix(md, "prev.md") {
		t.Fatalf("md path %s", md)
	}

	cur := &Report{Version: "b", Mode: ModeOffline, Provider: "fake"}
	good := goodResult(ModeOffline)
	Judge(voting, &good)
	cur.Cases = []Result{good}
	cur.Aggregate = Summarise(cur.Cases)
	cur.CompareWith(loaded, "prev.json")
	if len(cur.Compared.Cases) != 1 || !cur.Compared.Cases[0].NowPassed || cur.Compared.Cases[0].WasRepairs != 2 {
		t.Fatalf("case changes %+v", cur.Compared.Cases)
	}
	out := cur.Markdown()
	for _, want := range []string{"| voting | aws:serverless-container | yes | yes | 100% / 100%", "Pass rate | 100% (1/1)",
		"## Compared with prev.json", "| pass_rate | 0 | 1 | +1 | better |", "| voting | no → yes | 2 → 0 |"} {
		if !strings.Contains(out, want) {
			t.Errorf("markdown lacks %q:\n%s", want, out)
		}
	}
	if !strings.Contains(prev.Markdown(), "## Failures") {
		t.Error("failing run should list failures")
	}
}
