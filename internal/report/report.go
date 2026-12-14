// Package report renders a run for human review: the AI risk review of the plan and its
// Markdown review document, a self-contained HTML report (review.html) opened in the
// browser, and plain-text sections for the terminal. Sensitive values from the plan are
// always masked.
package report

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"html/template"
	"os"
	"path/filepath"
	"runtime"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/gates"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/tf"
)

// File is a named text file shown in the report (Terraform code, spec).
type File struct {
	Name    string
	Content string
}

// Input is everything the report shows. It is assembled by the pipeline from the run.
type Input struct {
	App, Environment, RunID, Kind, Outcome string
	Target                                 string
	TargetName                             string // friendly product name of the runtime, e.g. "ECS Fargate" ("" when unknown)
	Started                                time.Time
	Fingerprint                            string
	Spec                                   *spec.Spec
	SpecYAML                               string
	PlanJSON                               []byte
	PlanText                               string
	Summary                                *tf.Summary
	Gates                                  *gates.Report
	Cost                                   *tf.Cost // built-in cost estimate (nil when unknown)
	Review                                 *Review
	Remediations                           []remediate.Attempt
	Approval                               *approval.Record
	TerraformFiles                         []File
	Meta                                   [][2]string // extra run metadata (label, value)
	// DevProfile and EnvProfile are the environment profiles for "How this environment differs
	// from dev" (nil: the built-in profile of that name). Fill lists manual values the caller knows.
	DevProfile, EnvProfile *config.Environment
	Fill                   []FillValue
}

// TerraformFiles reads the deployment's *.tf files and backend.hcl.
func TerraformFiles(dir string) []File {
	var out []File
	paths, _ := filepath.Glob(filepath.Join(dir, "*.tf"))
	if b := filepath.Join(dir, "backend.hcl"); fileExists(b) {
		paths = append(paths, b)
	}
	sort.Strings(paths)
	for _, p := range paths {
		if b, err := os.ReadFile(p); err == nil { // #nosec G304 -- file of the run directory
			out = append(out, File{Name: filepath.Base(p), Content: string(b)})
		}
	}
	return out
}

func fileExists(p string) bool { _, err := os.Stat(p); return err == nil }

type view struct {
	Input
	Changes       []Change
	Groups        []Group
	Types         []TypeGroup
	Counts        map[string]int
	Total         int    // resources changed (create + update + replace + delete)
	NoChanges     bool   // the plan is known and changes nothing
	Cost          string // one-line cost ("" when unknown)
	CostLabel     string // source of the cost, e.g. "built-in estimate (approx., us-east-1 on-demand, …)"
	SpecNotes     []string
	Blocking      []gates.Finding
	Accepted      []gates.Finding
	Verified      []gates.Finding // plan-verified scanner false positives (not blocking, not register)
	Advisory      []gates.Finding
	Badge, Status string
	Generated     string
	State         State  // hero status badge and headline
	Subtitle      string // one or two plain sentences under the hero headline
	ReviewLabel   string // "Deployment review" or "Destroy review" (hero pill)
	ActionKeys    []string
	Cloud         string
	Files         []codeFile
	// Deterministic review sections (sections.go).
	Verdict     Verdict
	EnvDiff     []EnvDiffRow
	ShowEnvDiff bool // environment is not dev
	FillValues  []FillValue
	SecretsGen  []string
	Evidence    []Evidence
	NotManaged  []string
	Assumed     []string
}

// State is the overall status of the run shown in the hero badge and headline.
type State struct {
	Label  string // Awaiting approval | Blocked | Approved | Deployed | Destroyed | Failed | Not approved | No changes
	Class  string // good | warn | bad | info | neutral
	Phrase string // the accented end of the headline, e.g. "ready for approval." in "shop is ready for approval."
}

// codeFile is a text file with a stable anchor for the table of contents.
type codeFile struct {
	File
	ID string
}

// TypeGroup collects the changes to one resource type.
type TypeGroup struct {
	Type    string
	ID      string // anchor
	Changes []Change
	Counts  map[string]int
}

// TypeGroups organises changes by resource type: types with destructive changes first, then
// alphabetical; within a type by ActionOrder then address.
func TypeGroups(cs []Change) []TypeGroup {
	idx := map[string]int{}
	var gs []TypeGroup
	for _, c := range cs {
		i, ok := idx[c.Type]
		if !ok {
			gs = append(gs, TypeGroup{Type: c.Type, ID: "plan-" + slug(c.Type), Counts: map[string]int{}})
			i = len(gs) - 1
			idx[c.Type] = i
		}
		gs[i].Changes = append(gs[i].Changes, c)
		gs[i].Counts[c.Action]++
	}
	rank := map[string]int{}
	for i, a := range ActionOrder {
		rank[a] = i
	}
	for _, g := range gs {
		sort.SliceStable(g.Changes, func(i, j int) bool {
			a, b := g.Changes[i], g.Changes[j]
			if rank[a.Action] != rank[b.Action] {
				return rank[a.Action] < rank[b.Action]
			}
			return a.Address < b.Address
		})
	}
	destructive := func(g TypeGroup) bool { return g.Counts["delete"]+g.Counts["replace"] > 0 }
	sort.SliceStable(gs, func(i, j int) bool {
		if di, dj := destructive(gs[i]), destructive(gs[j]); di != dj {
			return di
		}
		return gs[i].Type < gs[j].Type
	})
	return gs
}

// slug turns s into an HTML id fragment: lowercase letters, digits and dashes.
func slug(s string) string {
	var b strings.Builder
	dash := false
	for _, r := range strings.ToLower(s) {
		if (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') {
			b.WriteRune(r)
			dash = false
		} else if !dash && b.Len() > 0 {
			b.WriteByte('-')
			dash = true
		}
	}
	return strings.TrimSuffix(b.String(), "-")
}

// state derives the hero status from the outcome, the approval, the checks and the plan.
func (v view) state() State {
	o := strings.ToLower(v.Outcome)
	switch {
	case o == "deployed and healthy":
		return State{"Deployed", "good", "deployed."}
	case o == "destroyed":
		return State{"Destroyed", "good", "destroyed."}
	case strings.HasPrefix(o, "not approved"):
		return State{"Not approved", "neutral", "not approved."}
	case strings.Contains(o, "failed") || strings.Contains(o, "unhealthy") || strings.Contains(o, "mismatch"):
		return State{"Failed", "bad", "failed."}
	case o == "blocked" || (v.Gates != nil && v.Gates.Blocked && v.Approval == nil):
		return State{"Blocked", "bad", "blocked."}
	case v.NoChanges && v.Kind == "destroy":
		return State{"No changes", "info", "already gone."}
	case v.NoChanges:
		return State{"No changes", "info", "up to date."}
	case v.Approval != nil && v.Approval.Approver != "", o == "cluster ready":
		return State{"Approved", "good", "approved."}
	case o == "" || o == "awaiting approval":
		return State{"Awaiting approval", "warn", "ready for approval."}
	}
	return State{v.Outcome, "neutral", strings.TrimSuffix(v.Outcome, ".") + "."}
}

// subtitle is the calm one-to-two-sentence summary under the hero headline.
func (v view) subtitle() string {
	where := v.Environment
	if v.Cloud != "" {
		where = strings.TrimSpace(where + " on " + v.Cloud)
		if v.TargetName != "" {
			where += " " + v.TargetName
		}
	}
	if where != "" {
		where = " for " + where
	}
	var first string
	switch {
	case v.NoChanges && v.Kind == "destroy":
		first = "The destroy plan" + where + " deletes nothing: no resources are deployed."
	case v.NoChanges:
		first = "The plan" + where + " changes nothing, so there is nothing to approve or apply."
	case v.Total > 0:
		var parts []string
		for _, a := range []string{"create", "update", "replace", "delete"} {
			if n := v.Counts[a]; n > 0 {
				parts = append(parts, fmt.Sprintf("%d to %s", n, a))
			}
		}
		noun := "resources"
		if v.Total == 1 {
			noun = "resource"
		}
		first = fmt.Sprintf("The plan%s changes %d %s: %s.", where, v.Total, noun, joinAnd(parts))
	default:
		first = "Review" + where + "."
	}
	var second string
	switch {
	case len(v.Blocking) > 0:
		second = fmt.Sprintf("%d blocking finding(s) must be fixed before it can be approved.", len(v.Blocking))
	case v.Gates != nil && v.Review != nil:
		second = fmt.Sprintf("No blocking findings; AI review: %s risk.", v.Review.RiskLevel)
	case v.Gates != nil:
		second = "No blocking findings."
	}
	return strings.TrimSpace(first + " " + second)
}

func joinAnd(p []string) string {
	switch len(p) {
	case 0:
		return ""
	case 1:
		return p[0]
	}
	return strings.Join(p[:len(p)-1], ", ") + " and " + p[len(p)-1]
}

func (in Input) view() (view, error) {
	cs, err := ParsePlan(in.PlanJSON)
	if err != nil {
		return view{}, err
	}
	v := view{Input: in, Changes: cs, Groups: Groups(cs), Types: TypeGroups(cs), Counts: Counts(cs), Generated: time.Now().UTC().Format("2006-01-02 15:04 MST")}
	v.Total = len(cs)
	v.NoChanges = v.Total == 0 && (len(in.PlanJSON) > 0 || in.Summary != nil)
	switch {
	case in.Cost != nil:
		v.Cost, v.CostLabel = in.Cost.Summary(), in.Cost.Label()
	case in.Gates != nil && in.Gates.MonthlyCost != "":
		v.Cost, v.CostLabel = in.Gates.MonthlyCost, "infracost estimate"
	}
	if in.Spec != nil {
		v.SpecNotes = in.Spec.Notes
	}
	v.Cloud = strings.ToUpper(strings.TrimSpace(strings.SplitN(in.Target, "/", 2)[0]))
	for _, f := range in.TerraformFiles {
		v.Files = append(v.Files, codeFile{File: f, ID: "code-" + slug(f.Name)})
	}
	if in.Gates != nil {
		for _, f := range in.Gates.Findings {
			switch {
			case f.Blocking:
				v.Blocking = append(v.Blocking, f)
			case f.Accepted != "":
				v.Accepted = append(v.Accepted, f)
			case f.Verified != "":
				v.Verified = append(v.Verified, f)
			default:
				v.Advisory = append(v.Advisory, f)
			}
		}
	}
	v.Badge = "neutral"
	if in.Review != nil {
		switch in.Review.Recommendation {
		case "approve":
			v.Badge = "good"
		case "approve_with_caution":
			v.Badge = "warn"
		case "do_not_approve":
			v.Badge = "bad"
		}
	}
	v.Status = in.Outcome
	if in.Approval != nil && in.Approval.Approver != "" {
		v.Status = fmt.Sprintf("%s · approved by %s at %s", in.Outcome, in.Approval.Approver, in.Approval.ApprovedAt.Format("2006-01-02 15:04 MST"))
	}
	v.FillValues = ValuesToFill(in.Spec, in.Fill)
	if in.Kind != "destroy" {
		v.Verdict = ComputeVerdict(in.Gates, in.Review, v.FillValues)
	} else {
		v.Verdict = ComputeVerdict(in.Gates, in.Review, nil)
	}
	if in.Environment != "" && in.Environment != config.DefaultEnvironment {
		v.ShowEnvDiff = true
		dev, e := ReviewContext{Dev: in.DevProfile, Env: in.EnvProfile}.profiles(in.Environment)
		v.EnvDiff = EnvDiff(in.Environment, dev, e)
	}
	v.SecretsGen = GeneratedSecrets(in.Spec)
	v.Evidence = RepoEvidence(in.Spec)
	v.NotManaged = NotManaged(in.Spec, v.FillValues)
	v.Assumed = Assumptions(in.Spec)
	v.State = v.state()
	v.Subtitle = v.subtitle()
	v.ActionKeys = []string{"create", "update", "replace", "delete"}
	v.ReviewLabel = "Deployment review"
	if in.Kind == "destroy" {
		v.ReviewLabel = "Destroy review"
	}
	return v, nil
}

var funcs = template.FuncMap{
	"human": func(s string) string { return strings.ReplaceAll(s, "_", " ") },
	"short": func(s string) string {
		if len(s) > 16 {
			return s[:16]
		}
		return s
	},
	"join":  func(p []string) string { return strings.Join(p, ", ") },
	"lines": func(s string) []string { return strings.Split(strings.TrimRight(s, "\n"), "\n") },
	"inc":   func(i int) int { return i + 1 },
	"title": func(s string) string {
		if s == "" {
			return s
		}
		return strings.ToUpper(s[:1]) + s[1:]
	},
	"dur":   func(d time.Duration) string { return d.Round(time.Second).String() },
	"multi": func(s string) bool { return strings.Contains(s, "\n") },
	"sign": func(a string) string {
		return map[string]string{"create": "+", "update": "~", "replace": "±", "delete": "−"}[a]
	},
}

var page = template.Must(template.New("report").Funcs(funcs).Parse(htmlTemplate))

// HTML renders the self-contained review report.
func HTML(in Input) ([]byte, error) {
	v, err := in.view()
	if err != nil {
		return nil, err
	}
	var b bytes.Buffer
	if err := page.Execute(&b, v); err != nil {
		return nil, err
	}
	return b.Bytes(), nil
}

// Write renders review.html into dir.
func Write(dir string, in Input) (string, error) {
	b, err := HTML(in)
	if err != nil {
		return "", err
	}
	path := filepath.Join(dir, "review.html")
	return path, os.WriteFile(path, b, 0o600)
}

// Opening files. `open file.html` on macOS uses the default app for .html files, which is often
// an editor, not the browser. HTML reports therefore go to the default web browser: the
// LaunchServices handler of the https scheme (`open -b <bundle id>`), else plain `open`.
// Elsewhere xdg-open is used.

// Seams for tests: the command runner, the OS and the home directory.
var (
	runCmd = func(name string, args ...string) (string, error) {
		ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
		defer cancel()
		res, err := execx.Run(ctx, execx.Cmd{Name: name, Args: args, Timeout: 15 * time.Second})
		return res.Stdout, err
	}
	goos    = runtime.GOOS
	homeDir = os.UserHomeDir
)

// Open opens path: HTML in the default web browser, anything else in its default application.
func Open(path string) error {
	if goos != "darwin" {
		_, err := runCmd("xdg-open", path)
		return err
	}
	if isHTML(path) {
		if id := BrowserBundleID(); id != "" {
			if _, err := runCmd("open", "-b", id, path); err == nil {
				return nil
			}
		}
	}
	if _, err := runCmd("open", path); err != nil {
		return fmt.Errorf("open %s: %w", path, err)
	}
	return nil
}

func isHTML(path string) bool {
	ext := strings.ToLower(filepath.Ext(path))
	return ext == ".html" || ext == ".htm"
}

// BrowserBundleID returns the bundle id of the default web browser on macOS (the https handler
// in LaunchServices, else the http one), or "" when it cannot be read.
func BrowserBundleID() string {
	home, err := homeDir()
	if err != nil {
		return ""
	}
	plist := filepath.Join(home, "Library", "Preferences", "com.apple.LaunchServices", "com.apple.launchservices.secure.plist")
	out, err := runCmd("plutil", "-convert", "json", "-o", "-", plist)
	if err != nil {
		return ""
	}
	return handlerFor(out, "https", "http")
}

// handlerFor picks LSHandlerRoleAll of the first scheme that has a handler.
func handlerFor(plistJSON string, schemes ...string) string {
	var doc struct {
		LSHandlers []struct {
			Scheme string `json:"LSHandlerURLScheme"`
			Role   string `json:"LSHandlerRoleAll"`
		} `json:"LSHandlers"`
	}
	if json.Unmarshal([]byte(plistJSON), &doc) != nil {
		return ""
	}
	for _, s := range schemes {
		for _, h := range doc.LSHandlers {
			if strings.EqualFold(h.Scheme, s) && h.Role != "" {
				return h.Role
			}
		}
	}
	return ""
}
