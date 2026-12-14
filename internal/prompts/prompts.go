// Package prompts holds the system prompts, versioned with the code.
package prompts

import _ "embed"

var (
	//go:embed spec.md
	Spec string
	//go:embed generate.md
	Generate string
	//go:embed repair.md
	Repair string
	//go:embed review.md
	Review string
	//go:embed remediate.md
	Remediate string
	//go:embed diagnose.md
	Diagnose string
	//go:embed target.md
	Target string
	//go:embed dockerfile.md
	Dockerfile string
	//go:embed triage.md
	Triage string
	//go:embed investigate.md
	Investigate string
)
