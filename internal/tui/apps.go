package tui

import (
	"encoding/json"
	"fmt"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	tea "github.com/charmbracelet/bubbletea"

	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/spec"
)

// App is one row of the home screen: a deployment and its last run.
type App struct {
	Name     string
	Target   string // cloud/runtime from deploy.yaml ("" when there is no spec)
	RunID    string
	RunKind  string
	Outcome  string // "" when the app has never run
	Started  time.Time
	Endpoint string // first healthy URL of the last run
	Review   string // review.html of the last run, when written
	LastLog  string // detailed log of the last command, when present
}

// LoadApps lists deployments/* under root with their last run. It only reads files, so it is
// safe while another engineer is deploying.
func LoadApps(root string) ([]App, error) {
	entries, err := os.ReadDir(filepath.Join(root, "deployments"))
	if os.IsNotExist(err) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	var apps []App
	for _, e := range entries {
		if !e.IsDir() || strings.HasPrefix(e.Name(), ".") {
			continue
		}
		apps = append(apps, loadApp(root, e.Name()))
	}
	sort.Slice(apps, func(i, j int) bool { return apps[i].Name < apps[j].Name })
	return apps, nil
}

func loadApp(root, name string) App {
	a := App{Name: name}
	if s, err := spec.Load(filepath.Join(root, "deployments", name, "deploy.yaml")); err == nil {
		a.Target = s.Target.Cloud + "/" + s.Target.Runtime
	}
	runs := filepath.Join(root, ".infra-pilot", "runs", name)
	if f := filepath.Join(runs, "last.log"); exists(f) {
		a.LastLog = f
	}
	r := lastRun(runs)
	if r == nil {
		return a
	}
	a.RunID, a.RunKind, a.Outcome, a.Started = r.ID, r.Kind, r.Outcome, r.Started
	res := pipeline.Result{Health: r.Health, Live: r.Live}
	if eps := res.Endpoints(); len(eps) > 0 && r.Kind != "destroy" {
		a.Endpoint = eps[0]
	}
	if f := filepath.Join(runs, r.ID, "review.html"); exists(f) {
		a.Review = f
	}
	return a
}

// lastRun reads the run named by runs/<app>/latest, else the newest run.json.
func lastRun(runs string) *pipeline.Run {
	if b, err := os.ReadFile(filepath.Join(runs, "latest")); err == nil { // #nosec G304 -- runs directory of the project
		if r := readRun(filepath.Join(runs, strings.TrimSpace(string(b)), "run.json")); r != nil {
			return r
		}
	}
	entries, _ := os.ReadDir(runs)
	for i := len(entries) - 1; i >= 0; i-- { // run ids are UTC timestamps: names sort by time
		if entries[i].IsDir() {
			if r := readRun(filepath.Join(runs, entries[i].Name(), "run.json")); r != nil {
				return r
			}
		}
	}
	return nil
}

func readRun(path string) *pipeline.Run {
	b, err := os.ReadFile(path) // #nosec G304 G703 -- run.json path listed from the project's runs directory
	if err != nil {
		return nil
	}
	r := &pipeline.Run{}
	if json.Unmarshal(b, r) != nil || r.ID == "" {
		return nil
	}
	return r
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }

// runFiles are the files behind a run: the Terraform code, the plan, the review and the log.
type runFiles struct {
	App, RunID string
	TFDir      string   // deployments/<app>/terraform
	TF         []string // existing .tf files, main.tf first, then custom.tf, providers.tf, the rest
	RunDir     string   // .infra-pilot/runs/<app>/<run>
	Plan       string   // plan.txt (it may not exist yet)
	PlanOK     bool     // plan.txt exists
	PlanJSON   bool     // plan.json exists (the plan can be rendered from it)
	Review     string   // review.html ("" when not written)
	Log        string   // last.log ("" when not known)
}

// locate finds the files of the current run (approval, result or the run in progress).
func (m Model) locate() runFiles {
	f := runFiles{App: m.eventApp, RunID: m.runID}
	if f.App == "" {
		f.App = m.runApp
	}
	review := ""
	if r := m.result; r != nil {
		if r.App != "" {
			f.App = r.App
		}
		if r.RunID != "" {
			f.RunID = r.RunID
		}
		review = r.Review
	}
	if a := m.approval; a != nil {
		if a.req.App != "" {
			f.App = a.req.App
		}
		if a.req.RunID != "" {
			f.RunID = a.req.RunID
		}
		review = a.req.ReviewPath
	}
	runs := filepath.Join(m.opt.Root, ".infra-pilot", "runs", f.App)
	switch {
	case f.RunID != "" && f.App != "":
		f.RunDir = filepath.Join(runs, f.RunID)
	case review != "":
		f.RunDir = filepath.Dir(review)
	}
	if f.App != "" {
		f.TFDir = filepath.Join(m.opt.Root, "deployments", f.App, "terraform")
		f.TF = tfFiles(f.TFDir)
	}
	if f.RunDir != "" {
		f.Plan = filepath.Join(f.RunDir, "plan.txt")
		f.PlanOK = exists(f.Plan)
		f.PlanJSON = exists(filepath.Join(f.RunDir, "plan.json"))
		if r := filepath.Join(f.RunDir, "review.html"); exists(r) {
			f.Review = r
		}
	}
	switch {
	case m.logPath != "":
		f.Log = m.logPath
	case f.App != "" && exists(filepath.Join(runs, "last.log")):
		f.Log = filepath.Join(runs, "last.log")
	}
	return f
}

// tfFiles lists the Terraform files of dir: main.tf, custom.tf, providers.tf, then the rest.
func tfFiles(dir string) []string {
	paths, _ := filepath.Glob(filepath.Join(dir, "*.tf"))
	rank := map[string]int{"main.tf": 0, "custom.tf": 1, "providers.tf": 2}
	sort.SliceStable(paths, func(i, j int) bool {
		ri, ok := rank[filepath.Base(paths[i])]
		if !ok {
			ri = 3
		}
		rj, ok := rank[filepath.Base(paths[j])]
		if !ok {
			rj = 3
		}
		if ri != rj {
			return ri < rj
		}
		return paths[i] < paths[j]
	})
	return paths
}

// fileURL is a clickable link to a local file (spaces escaped, so terminals detect it).
func fileURL(path string) string {
	if path == "" {
		return ""
	}
	if abs, err := filepath.Abs(path); err == nil {
		path = abs
	}
	return (&url.URL{Scheme: "file", Path: path}).String()
}

// hyperlink makes text a terminal hyperlink (OSC 8) to target; terminals without hyperlinks
// show the text only.
func hyperlink(target, text string) string {
	return "\x1b]8;;" + target + "\x1b\\" + text + "\x1b]8;;\x1b\\"
}

// rel shortens path to the project root for display.
func (m Model) rel(path string) string {
	if m.opt.Root == "" {
		return path
	}
	if r, err := filepath.Rel(m.opt.Root, path); err == nil && !strings.HasPrefix(r, "..") {
		return r
	}
	return path
}

// planMsg carries the plan for the pager (read or rendered off the UI loop).
type planMsg struct {
	text, path, note string
	err              error
	back             screen
}

// loadPlan reads plan.txt; when it is missing it renders the plan the way
// `infra-pilot show --section plan` does (Options.PlanText), from the saved plan.json.
func (m Model) loadPlan(f runFiles, back screen) tea.Cmd {
	render, cfg := m.opt.PlanText, m.configPath()
	return func() tea.Msg {
		if f.RunDir == "" {
			return planMsg{err: fmt.Errorf("no run yet: the plan is written after the plan stage"), back: back}
		}
		if b, err := os.ReadFile(f.Plan); err == nil {
			return planMsg{text: string(b), path: f.Plan, back: back}
		}
		if render == nil {
			return planMsg{err: fmt.Errorf("%s is not written yet", f.Plan), back: back}
		}
		text, err := render(cfg, f.App, f.RunID)
		if err != nil {
			return planMsg{err: fmt.Errorf("plan: %w", err), back: back}
		}
		return planMsg{text: text, path: filepath.Join(f.RunDir, "plan.json"), back: back,
			note: "plan.txt is not written: shown from plan.json, as `infra-pilot show --section plan`"}
	}
}

// codeText joins the Terraform files, each under a header with its path.
func (m Model) codeText(files []string) (string, error) {
	var b strings.Builder
	for _, p := range files {
		c, err := os.ReadFile(p) // #nosec G304 -- file of a run directory
		if err != nil {
			return "", err
		}
		name := filepath.Base(p)
		fmt.Fprintf(&b, "%s %s\n\n%s\n\n", sTitle.Render("── "+name+" "+strings.Repeat("─", max(3, 30-len(name)))), sDim.Render(hyperlink(fileURL(p), m.rel(p))), strings.TrimRight(string(c), "\n"))
	}
	return b.String(), nil
}
