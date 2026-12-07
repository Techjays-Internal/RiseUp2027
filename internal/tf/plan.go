package tf

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"sort"
	"strings"

	tfjson "github.com/hashicorp/terraform-json"
)

// Plan summary: a Terraform JSON plan summarised deterministically (so the AI reviews a
// compact, factual summary), and the fingerprint of the exact plan that is approved.

// Change is one resource change in a plan.
type Change struct {
	Address string   `json:"address"`
	Type    string   `json:"type"`
	Actions []string `json:"actions"`
}

type Summary struct {
	Create  int            `json:"create"`
	Update  int            `json:"update"`
	Replace int            `json:"replace"`
	Delete  int            `json:"delete"`
	NoOp    int            `json:"no_op"`
	ByType  map[string]int `json:"resources_by_type"`
	Risky   []Change       `json:"destructive_changes"`
	Changes []Change       `json:"changes"`
}

// Summarise parses `terraform show -json` output.
func Summarise(planJSON []byte) (*Summary, error) {
	var p tfjson.Plan
	if err := p.UnmarshalJSON(planJSON); err != nil {
		return nil, fmt.Errorf("parse plan: %w", err)
	}
	s := &Summary{ByType: map[string]int{}}
	for _, rc := range p.ResourceChanges {
		if rc.Mode != tfjson.ManagedResourceMode || rc.Change == nil {
			continue
		}
		a := rc.Change.Actions
		var acts []string
		for _, x := range a {
			acts = append(acts, string(x))
		}
		c := Change{Address: rc.Address, Type: rc.Type, Actions: acts}
		switch {
		case a.NoOp() || a.Read():
			s.NoOp++
			continue
		case a.Create():
			s.Create++
		case a.Update():
			s.Update++
		case a.Replace():
			s.Replace++
			s.Risky = append(s.Risky, c)
		case a.Delete():
			s.Delete++
			s.Risky = append(s.Risky, c)
		}
		s.ByType[rc.Type]++
		s.Changes = append(s.Changes, c)
	}
	sort.Slice(s.Changes, func(i, j int) bool { return s.Changes[i].Address < s.Changes[j].Address })
	return s, nil
}

// Text renders the summary for prompts and reports.
func (s *Summary) Text() string {
	var b strings.Builder
	fmt.Fprintf(&b, "Plan: %d to create, %d to update, %d to replace, %d to delete.\n", s.Create, s.Update, s.Replace, s.Delete)
	types := make([]string, 0, len(s.ByType))
	for t := range s.ByType {
		types = append(types, t)
	}
	sort.Strings(types)
	b.WriteString("Resources by type:\n")
	for _, t := range types {
		fmt.Fprintf(&b, "  %-45s %d\n", t, s.ByType[t])
	}
	if len(s.Risky) > 0 {
		b.WriteString("Destructive changes:\n")
		for _, c := range s.Risky {
			fmt.Fprintf(&b, "  %s %v\n", c.Address, c.Actions)
		}
	}
	return b.String()
}

// Fingerprint hashes the saved plan and the provider lock file together, so an
// approval covers exactly this plan with exactly these provider versions.
func Fingerprint(planFile, lockFile string) (string, error) {
	h := sha256.New()
	for _, f := range []string{planFile, lockFile} {
		fh, err := os.Open(f) // #nosec G304 -- plan and lock file of the run
		if err != nil {
			return "", err
		}
		_, err = io.Copy(h, fh)
		_ = fh.Close() // read-only
		if err != nil {
			return "", err
		}
		h.Write([]byte{0})
	}
	return hex.EncodeToString(h.Sum(nil)), nil
}
