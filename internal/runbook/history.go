package runbook

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
)

// RolledBackFrom reads the triage records under runsDir (triage-*/result.json) and returns the
// task definitions ("family:revision") that an approved, successful ecs.rollback_task_definition
// step moved a service away from. Unreadable records are skipped: the result only narrows the
// rollback target, it never widens what a runbook may do.
func RolledBackFrom(runsDir string) map[string]bool {
	out := map[string]bool{}
	dirs, _ := filepath.Glob(filepath.Join(runsDir, "triage-*", "result.json"))
	for _, p := range dirs {
		b, err := os.ReadFile(p)
		if err != nil {
			continue
		}
		var r struct {
			Steps []struct {
				Action string `json:"action"`
				Status string `json:"status"`
				Detail string `json:"detail"`
			} `json:"steps"`
		}
		if json.Unmarshal(b, &r) != nil {
			continue
		}
		for _, s := range r.Steps {
			if s.Action != "ecs.rollback_task_definition" || s.Status != "ok" {
				continue
			}
			if from, _, ok := strings.Cut(s.Detail, " -> "); ok && strings.Contains(from, ":") {
				out[strings.TrimSpace(from)] = true
			}
		}
	}
	return out
}
