package pipeline

import "testing"

func TestFirstLineKeepsListItems(t *testing.T) {
	if got := firstLine("generated Terraform still fails after 2 repairs:\n  - main.tf line 3: x\n  - main.tf line 9: y"); got != "generated Terraform still fails after 2 repairs: main.tf line 3: x; main.tf line 9: y" {
		t.Fatal(got)
	}
	if got := firstLine("plan failed\nmore detail"); got != "plan failed" {
		t.Fatal(got)
	}
}
