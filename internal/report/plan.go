package report

import (
	"encoding/json"
	"fmt"
	"regexp"
	"sort"
	"strings"
)

// Masked replaces any value that is sensitive or looks secret.
const Masked = "(sensitive value hidden)"

// Unknown marks values Terraform only learns during apply.
const Unknown = "(known after apply)"

var (
	secretKey   = regexp.MustCompile(`(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential|auth_token)`)
	secretValue = regexp.MustCompile(`(?i)(://[^/\s:@]+:[^/\s@]+@|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY)`)
)

// Attr is one attribute of a resource change.
type Attr struct {
	Name    string
	Before  string
	After   string
	Changed bool
	Masked  bool
}

// Change is one resource change with its attributes.
type Change struct {
	Address string
	Module  string
	Type    string
	Action  string // create | update | replace | delete
	Attrs   []Attr
}

// Group collects the changes of one action in one module.
type Group struct {
	Action  string
	Module  string
	Changes []Change
}

type rawChange struct {
	Address string `json:"address"`
	Module  string `json:"module_address"`
	Mode    string `json:"mode"`
	Type    string `json:"type"`
	Change  struct {
		Actions         []string        `json:"actions"`
		Before          json.RawMessage `json:"before"`
		After           json.RawMessage `json:"after"`
		AfterUnknown    json.RawMessage `json:"after_unknown"`
		BeforeSensitive json.RawMessage `json:"before_sensitive"`
		AfterSensitive  json.RawMessage `json:"after_sensitive"`
	} `json:"change"`
}

// ActionOrder is the display order of actions.
var ActionOrder = []string{"delete", "replace", "update", "create"}

func action(acts []string) string {
	has := func(a string) bool {
		for _, x := range acts {
			if x == a {
				return true
			}
		}
		return false
	}
	switch {
	case has("create") && has("delete"):
		return "replace"
	case has("create"):
		return "create"
	case has("delete"):
		return "delete"
	case has("update"):
		return "update"
	}
	return "" // no-op / read
}

// ParsePlan extracts managed resource changes with masked attributes.
func ParsePlan(planJSON []byte) ([]Change, error) {
	var p struct {
		ResourceChanges []rawChange `json:"resource_changes"`
	}
	if len(planJSON) == 0 {
		return nil, nil
	}
	if err := json.Unmarshal(planJSON, &p); err != nil {
		return nil, fmt.Errorf("parse plan: %w", err)
	}
	var out []Change
	for _, rc := range p.ResourceChanges {
		a := action(rc.Change.Actions)
		if rc.Mode != "managed" || a == "" {
			continue
		}
		module := rc.Module
		if module == "" {
			module = "(root)"
		}
		out = append(out, Change{Address: rc.Address, Module: module, Type: rc.Type, Action: a, Attrs: attrs(rc, a)})
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Address < out[j].Address })
	return out, nil
}

// Groups organises changes by action (ActionOrder) then module.
func Groups(cs []Change) []Group {
	idx := map[string]int{}
	var gs []Group
	for _, a := range ActionOrder {
		for _, c := range cs {
			if c.Action != a {
				continue
			}
			k := a + "|" + c.Module
			i, ok := idx[k]
			if !ok {
				gs = append(gs, Group{Action: a, Module: c.Module})
				i = len(gs) - 1
				idx[k] = i
			}
			gs[i].Changes = append(gs[i].Changes, c)
		}
	}
	return gs
}

// Counts returns the number of changes per action.
func Counts(cs []Change) map[string]int {
	m := map[string]int{}
	for _, c := range cs {
		m[c.Action]++
	}
	return m
}

func obj(raw json.RawMessage) map[string]any {
	var m map[string]any
	_ = json.Unmarshal(raw, &m)
	return m
}

// sensitive reports whether key is marked sensitive in a *_sensitive structure.
func sensitive(raw json.RawMessage, key string) bool {
	var whole bool
	if json.Unmarshal(raw, &whole) == nil {
		return whole
	}
	m := obj(raw)
	if m == nil {
		return false
	}
	return containsTrue(m[key])
}

func containsTrue(v any) bool {
	switch t := v.(type) {
	case bool:
		return t
	case map[string]any:
		for _, x := range t {
			if containsTrue(x) {
				return true
			}
		}
	case []any:
		for _, x := range t {
			if containsTrue(x) {
				return true
			}
		}
	}
	return false
}

func attrs(rc rawChange, act string) []Attr {
	before, after := obj(rc.Change.Before), obj(rc.Change.After)
	unknown := obj(rc.Change.AfterUnknown)
	keys := map[string]bool{}
	for k := range before {
		keys[k] = true
	}
	for k := range after {
		keys[k] = true
	}
	for k, v := range unknown {
		if containsTrue(v) {
			keys[k] = true
		}
	}
	names := make([]string, 0, len(keys))
	for k := range keys {
		names = append(names, k)
	}
	sort.Strings(names)
	var out []Attr
	for _, k := range names {
		bv, bok := before[k]
		av, aok := after[k]
		unk := containsTrue(unknown[k])
		mask := sensitive(rc.Change.BeforeSensitive, k) || sensitive(rc.Change.AfterSensitive, k) || secretKey.MatchString(k)
		a := Attr{Name: k, Before: render(bv, bok), After: render(av, aok)}
		if unk {
			a.After = Unknown
		}
		if !mask && (secretValue.MatchString(a.Before) || secretValue.MatchString(a.After)) {
			mask = true
		}
		if mask {
			a.Masked = true
			if bok && bv != nil {
				a.Before = Masked
			}
			if (aok && av != nil) || unk {
				a.After = Masked
			}
		}
		a.Changed = a.Before != a.After || unk
		// Keep the plan readable: on create, skip empty/null attributes; on update, show changes only.
		switch act {
		case "create":
			if !unk && (!aok || isEmpty(av)) {
				continue
			}
		case "update", "replace":
			if !a.Changed {
				continue
			}
		case "delete":
			if !bok || isEmpty(bv) {
				continue
			}
		}
		out = append(out, a)
	}
	return out
}

func isEmpty(v any) bool {
	switch t := v.(type) {
	case nil:
		return true
	case string:
		return t == ""
	case []any:
		return len(t) == 0
	case map[string]any:
		return len(t) == 0
	}
	return false
}

// render prints a value compactly; JSON documents held in strings are pretty-printed.
func render(v any, ok bool) string {
	if !ok || v == nil {
		return ""
	}
	if s, isStr := v.(string); isStr {
		t := strings.TrimSpace(s)
		if (strings.HasPrefix(t, "{") || strings.HasPrefix(t, "[")) && json.Valid([]byte(t)) {
			var x any
			_ = json.Unmarshal([]byte(t), &x)
			b, _ := json.MarshalIndent(x, "", "  ")
			return string(b)
		}
		return s
	}
	b, _ := json.Marshal(v)
	return string(b)
}
