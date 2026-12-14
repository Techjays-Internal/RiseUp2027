// Package tui is the full-screen terminal UI of infra-pilot (`infra-pilot ui`): deployments
// and their last run, live pipeline progress, the approval screen and the result. It runs the
// pipeline in-process through a Runner and the pipeline's Events/ApproveFunc hooks; it never
// approves on its own (see approval.Ask).
package tui

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/charmbracelet/bubbles/spinner"
	"github.com/charmbracelet/bubbles/textinput"
	tea "github.com/charmbracelet/bubbletea"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/term"
)

// Options configure the UI.
type Options struct {
	Context       context.Context // cancelled on SIGINT/SIGTERM (nil: background)
	Root          string          // project root (deployments/, .infra-pilot/)
	ConfigPath    string          // default config (local emulators)
	AWSConfigPath string          // real AWS config ("" when there is none)
	StartAWS      bool            // start in real-AWS mode
	// RealAWS: the single run's own config (ConfigPath) targets a real AWS account (emulator: false),
	// whatever the file is called. Only the badge uses it; the run still uses ConfigPath as given.
	RealAWS bool
	Runner  Runner
	Open    func(path string) error // opens a file in the default application
	// Start runs this request at once, straight into the run view (deploy, apply and destroy
	// open the UI this way on an interactive terminal). Target is the app or repository path.
	Start *Request
	// Single leaves the UI after the result instead of returning to the home screen.
	Single bool
	// Color colours the result box (a real terminal without NO_COLOR).
	Color bool
	// PlanText renders the plan of a run when plan.txt is missing, as
	// `infra-pilot show --section plan` does (nil: only plan.txt is shown).
	PlanText func(configPath, app, runID string) (string, error)
}

type screen int

const (
	screenHome screen = iota
	screenInput
	screenRun
	screenApproval
	screenResult
	screenPager  // full-screen viewer: run log, last.log, plan, Terraform code
	screenDecide // keep or destroy what a stopped apply created
)

// stageRow is one line of the run view: a stage, or a marker (new run, fix round).
type stageRow struct {
	name, status, detail string
	start                time.Time
	dur                  time.Duration
	marker               string
}

// Model is the Bubble Tea model.
type Model struct {
	opt           Options
	ctx           context.Context
	width, height int
	screen        screen
	status        string // one-line feedback (errors, hints)

	// home
	apps   []App
	cursor int
	aws    bool

	input textinput.Model // repository path (screenInput) or "yes" (approval prompt)

	// run
	job        *job
	running    bool
	quitArmed  bool
	runApp     string
	eventApp   string // the app named by the pipeline's events (a repository path resolves to it)
	runID      string
	rows       []stageRow
	fix        string   // current self-healing round
	logs       []string // the run's output, bounded by maxLogLines
	log        logPane  // the run view's log pane
	spin       spinner.Model
	approval   *approvalMsg
	decision   *decideMsg // keep-or-destroy question after a stopped apply
	confirming bool       // typing the confirmation (yes on approval, destroy on the decision)
	stopping   bool       // a graceful stop was requested: Terraform finishes in-flight changes

	// result
	result  *pipeline.Result
	err     error
	logPath string
	started time.Time     // when the run started
	elapsed time.Duration // total time of the finished run
	files   runFiles      // Terraform, plan, review and log of the run (approval and result)

	pg pager // full-screen viewer
}

// New returns the model; Init loads the deployments.
func New(opt Options) Model {
	ctx := opt.Context
	if ctx == nil {
		ctx = context.Background()
	}
	ti := textinput.New()
	ti.CharLimit = 512
	sp := spinner.New()
	sp.Spinner = spinner.Dot
	return Model{opt: opt, ctx: ctx, width: 100, height: 30, aws: opt.StartAWS && opt.AWSConfigPath != "",
		input: ti, spin: sp, log: newLogPane(100, 10), pg: newPager()}
}

type appsMsg struct {
	apps []App
	err  error
}

func (m Model) loadApps() tea.Cmd {
	root := m.opt.Root
	return func() tea.Msg { a, err := LoadApps(root); return appsMsg{a, err} }
}

// startMsg starts Options.Start once the program runs.
type startMsg struct{}

func (m Model) Init() tea.Cmd {
	if m.opt.Start != nil {
		return func() tea.Msg { return startMsg{} }
	}
	return m.loadApps()
}

// Result is the outcome of the last run (nil when the run ended before it had one).
func (m Model) Result() *pipeline.Result { return m.result }

// RunErr is the error of the last finished run.
func (m Model) RunErr() error { return m.err }

// LogPath is the detailed log (last.log) of the last finished run.
func (m Model) LogPath() string { return m.logPath }

// Elapsed is the total time of the last finished run.
func (m Model) Elapsed() time.Duration { return m.elapsed }

// Running reports whether a pipeline run is still in progress.
func (m Model) Running() bool { return m.running }

// Wait blocks until a cancelled run has stopped (its Terraform and Docker processes are killed
// through the context, as with Ctrl+C in the CLI), or the timeout passes.
func (m Model) Wait(timeout time.Duration) bool {
	if m.job == nil {
		return true
	}
	select {
	case <-m.job.done:
		return true
	case <-time.After(timeout):
		return false
	}
}

func (m Model) configPath() string {
	if m.aws {
		return m.opt.AWSConfigPath
	}
	return m.opt.ConfigPath
}

func (m Model) Update(msg tea.Msg) (tea.Model, tea.Cmd) {
	switch msg := msg.(type) {
	case tea.WindowSizeMsg:
		if msg.Width > 0 && msg.Height > 0 { // some pseudo-terminals report 0x0: keep the defaults
			m.width, m.height = msg.Width, msg.Height
		}
		m.resize()
		return m, nil
	case startMsg:
		return m.startRun(m.opt.Start.Action, m.opt.Start.Target)
	case appsMsg:
		m.apps = msg.apps
		if msg.err != nil {
			m.status = "could not list deployments: " + msg.err.Error()
		}
		if m.cursor >= len(m.apps) {
			m.cursor = max(0, len(m.apps)-1)
		}
		return m, nil
	case tea.MouseMsg:
		switch m.screen {
		case screenRun:
			m.log.mouse(msg)
		case screenPager:
			m.pg.pane.mouse(msg)
		}
		return m, nil
	case planMsg:
		if msg.err != nil {
			m.status = msg.err.Error()
			return m, nil
		}
		if m.screen != msg.back { // the screen changed while the plan was read (e.g. approval)
			m.status = ""
			return m, nil
		}
		m.openPager(pagerPlan, "Plan · "+m.files.App+" run "+m.files.RunID, msg.path, msg.note, msg.text)
		return m, nil
	case spinner.TickMsg:
		if !m.running {
			return m, nil
		}
		var cmd tea.Cmd
		m.spin, cmd = m.spin.Update(msg)
		return m, cmd
	case eventMsg:
		m.onEvent(msg.e)
		m.resize() // the stage list may have grown: keep the run view within the screen
		return m, m.job.listen()
	case logMsg:
		m.appendLog(msg.line)
		return m, m.job.listen()
	case approvalMsg:
		m.approval = &msg
		m.confirming = false
		m.screen = screenApproval // also from a viewer: the approval needs attention
		m.files = m.locate()
		return m, m.job.listen()
	case decideMsg:
		m.decision = &msg
		m.confirming, m.stopping = false, false
		m.input.Blur()
		m.screen = screenDecide // also from a viewer: the decision needs attention
		m.files = m.locate()
		return m, m.job.listen()
	case doneMsg:
		m.running, m.quitArmed, m.stopping, m.decision = false, false, false, nil
		m.err, m.logPath = msg.err, msg.logPath
		m.elapsed = time.Since(m.started).Round(time.Second)
		if m.approval != nil { // the run ended while waiting (e.g. cancelled): drop the screen
			m.approval = nil
		}
		m.files = m.locate()
		if m.screen != screenPager {
			m.screen = screenResult
		} else {
			m.pg.back = screenResult
		}
		if m.opt.Single {
			return m, nil
		}
		return m, m.loadApps()
	case tea.KeyMsg:
		return m.onKey(msg)
	}
	return m, nil
}

func (m *Model) onEvent(e pipeline.Event) {
	if e.App != "" {
		m.eventApp = e.App
	}
	switch e.Kind {
	case pipeline.EventRunStarted:
		if m.runID != "" {
			m.rows = append(m.rows, stageRow{marker: fmt.Sprintf("%s run %s", e.RunKind, e.RunID)})
		}
		m.runID = e.RunID
	case pipeline.EventStageBegin:
		m.rows = append(m.rows, stageRow{name: e.Stage.Name, status: "running", start: time.Now()})
	case pipeline.EventStageEnd:
		for i := len(m.rows) - 1; i >= 0; i-- {
			if m.rows[i].name == e.Stage.Name && m.rows[i].status == "running" {
				m.rows[i].status, m.rows[i].detail, m.rows[i].dur = e.Stage.Status, e.Stage.Detail, e.Stage.Duration
				return
			}
		}
		m.rows = append(m.rows, stageRow{name: e.Stage.Name, status: e.Stage.Status, detail: e.Stage.Detail, dur: e.Stage.Duration})
	case pipeline.EventFixRound:
		m.fix = fmt.Sprintf("self-healing round %d/%d — %s", e.Round, e.Max, firstLine(e.Detail))
		m.rows = append(m.rows, stageRow{marker: "↻ " + m.fix})
	case pipeline.EventResult:
		m.result = e.Result
		m.runID = e.RunID
	}
}

// appendLog adds a line of the run's output to the log pane (and the log viewer when open).
func (m *Model) appendLog(line string) {
	m.logs = append(m.logs, line)
	dropped := 0
	if len(m.logs) > maxLogLines {
		dropped = len(m.logs) - maxLogLines
		m.logs = append([]string(nil), m.logs[dropped:]...)
	}
	m.log.set(strings.Join(m.logs, "\n"), 1, dropped)
	if m.screen == screenPager && m.pg.kind == pagerLog {
		m.pg.setLines(m.logs, 1, dropped)
	}
}

// startRun begins a deploy or destroy of target.
func (m Model) startRun(a Action, target string) (Model, tea.Cmd) {
	if m.opt.Runner == nil {
		m.status = "no pipeline runner configured"
		return m, nil
	}
	req := Request{Action: a, Target: target, ConfigPath: m.configPath(), AWS: m.aws}
	m.job = startJob(m.ctx, m.opt.Runner, req)
	m.running, m.quitArmed = true, false
	m.runApp = strings.ToLower(filepath.Base(strings.TrimRight(target, "/")))
	m.runID, m.eventApp, m.rows, m.fix, m.logs = "", "", nil, "", nil
	m.result, m.err, m.logPath, m.approval, m.status, m.files = nil, nil, "", nil, "", runFiles{}
	m.started, m.elapsed = time.Now(), 0
	m.log.reset("")
	m.screen = screenRun
	m.resize()
	return m, tea.Batch(m.job.listen(), m.spin.Tick)
}

func (m *Model) resize() {
	m.log.vp.Width = max(20, m.width-2)
	m.log.vp.Height = max(3, m.height-m.stageLines()-7)
	if m.log.follow {
		m.log.vp.GotoBottom()
	}
	m.pg.pane.vp.Width = max(20, m.width)
	m.pg.pane.vp.Height = max(3, m.height-5)
	m.pg.search.Width = max(20, m.width-10)
	m.input.Width = max(20, m.width-40)
}

// stageLines is how many rows the stage list may take in the run view.
func (m *Model) stageLines() int { return min(len(m.rows), max(4, m.height/2-4)) }

func (m Model) onKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	key := k.String()
	if key == "Q" && m.stopping && m.running { // the second, explicit stop: kill Terraform
		return m.forceStop()
	}
	if m.screen == screenPager && key != "ctrl+c" { // q leaves the viewer, not the program
		return m.pagerKey(k)
	}
	if key == "ctrl+c" || (key == "q" && m.screen != screenInput && !m.confirming) {
		return m.quit(key)
	}
	m.quitArmed = false
	switch m.screen {
	case screenHome:
		return m.homeKey(key)
	case screenInput:
		switch key {
		case "esc":
			m.screen = screenHome
			return m, nil
		case "enter":
			v := strings.TrimSpace(m.input.Value())
			if v == "" {
				return m, nil
			}
			return m.startRun(ActionDeploy, expandHome(v))
		}
		var cmd tea.Cmd
		m.input, cmd = m.input.Update(k)
		return m, cmd
	case screenRun:
		if key == "l" {
			return m.openLog(screenRun), nil
		}
		m.log.key(key)
		return m, nil
	case screenApproval:
		return m.approvalKey(k)
	case screenDecide:
		return m.decideKey(k)
	case screenResult:
		switch key {
		case "enter", "esc", "h":
			if m.opt.Single {
				return m, tea.Quit
			}
			m.screen = screenHome
			return m, m.loadApps()
		case "l":
			return m.openLog(screenResult), nil
		case "p":
			return m, m.planCmd()
		case "c":
			return m.openCode(), nil
		case "o":
			switch {
			case m.result != nil && m.result.Review != "":
				m.open(m.result.Review)
			case m.files.Review != "":
				m.open(m.files.Review)
			default:
				m.status = "no review.html for this run"
			}
		case "g":
			if m.result != nil && m.result.Diagnosis != "" {
				m.open(m.result.Diagnosis)
			}
		}
		return m, nil
	}
	return m, nil
}

// quit leaves the UI. A run in progress needs a second press, which stops it like Ctrl+C in the
// CLI: during terraform apply Terraform is interrupted safely (it finishes in-flight changes,
// saves the state) and the UI stays for the keep-or-destroy decision; otherwise the run is
// cancelled and the UI quits. A pending approval is refused, never granted; a pending decision
// keeps the resources.
func (m Model) quit(key string) (tea.Model, tea.Cmd) {
	if m.running && m.stopping {
		if key == "ctrl+c" { // like a second Ctrl+C in the CLI
			return m.forceStop()
		}
		m.status = stoppingText + " · press Q to force-kill"
		return m, nil
	}
	if m.running && !m.quitArmed {
		m.quitArmed = true
		m.status = "a run is in progress: press q again to stop it (during apply Terraform stops safely and you choose keep or destroy)"
		return m, nil
	}
	m.release()
	if m.job != nil && m.running {
		if m.job.stop.Request() == execx.StopGraceful {
			m.stopping, m.quitArmed = true, false
			m.status = ""
			return m, nil
		}
	}
	return m, tea.Quit
}

// stoppingText is shown while Terraform finishes its in-flight changes after a stop request.
const stoppingText = "stopping safely — letting Terraform finish in-flight changes…"

// forceStop kills the run (Terraform's process group) after a graceful stop was requested, and
// quits. The state lock may stay held; the next plan or destroy releases it if it is stale.
func (m Model) forceStop() (tea.Model, tea.Cmd) {
	m.release()
	if m.job != nil {
		m.job.stop.Force()
	}
	return m, tea.Quit
}

// release answers a pending approval (refused) or decision (keep) before the run stops.
func (m *Model) release() {
	if m.approval != nil {
		m.approval.reply <- false
		m.approval = nil
	}
	if m.decision != nil {
		m.decision.reply <- pipeline.StopKeep
		m.decision = nil
	}
}

// decideKey: after a stopped apply, k keeps what was created; d opens the confirm prompt where
// only a typed "destroy" + Enter destroys. Nothing destroys by default.
func (m Model) decideKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	key := k.String()
	if m.confirming {
		switch key {
		case "esc":
			m.confirming = false
			m.input.Blur()
			m.status = ""
			return m, nil
		case "enter":
			if !strings.EqualFold(strings.TrimSpace(m.input.Value()), "destroy") {
				m.status = "type destroy to remove them, or Esc to go back"
				return m, nil
			}
			return m.choose(pipeline.StopDestroy)
		}
		var cmd tea.Cmd
		m.input, cmd = m.input.Update(k)
		return m, cmd
	}
	switch key {
	case "k":
		return m.choose(pipeline.StopKeep)
	case "d":
		m.confirming = true
		m.status = ""
		m.input.SetValue("")
		m.input.Placeholder = "destroy"
		m.input.Focus()
		return m, textinput.Blink
	case "l":
		return m.openLog(screenDecide), nil
	}
	return m, nil
}

func (m Model) choose(d pipeline.StopDecision) (tea.Model, tea.Cmd) {
	m.decision.reply <- d
	m.decision, m.confirming = nil, false
	m.input.Blur()
	m.status = "keeping the resources"
	if d == pipeline.StopDestroy {
		m.status = "destroy chosen: planning the removal (it must only delete)…"
	}
	m.screen = screenRun
	return m, nil
}

func (m Model) homeKey(key string) (tea.Model, tea.Cmd) {
	m.status = ""
	sel := m.selected()
	switch key {
	case "up", "k":
		if m.cursor > 0 {
			m.cursor--
		}
	case "down", "j":
		if m.cursor < len(m.apps)-1 {
			m.cursor++
		}
	case "enter", "d":
		if sel == nil {
			m.status = "no deployment selected; press n to deploy a repository"
			return m, nil
		}
		return m.startRun(ActionDeploy, sel.Name)
	case "x":
		if sel == nil {
			return m, nil
		}
		return m.startRun(ActionDestroy, sel.Name)
	case "t":
		if sel == nil {
			return m, nil
		}
		return m.startRun(ActionTriage, sel.Name)
	case "n":
		m.input.SetValue("")
		m.input.Placeholder = "../test-repos/my-app  (repository path or app name)"
		m.input.Focus()
		m.screen = screenInput
		return m, textinput.Blink
	case "o":
		if sel == nil || sel.Review == "" {
			m.status = "no review for this deployment yet"
			return m, nil
		}
		m.open(sel.Review)
	case "l":
		if sel == nil || sel.LastLog == "" {
			m.status = "no log for this deployment yet"
			return m, nil
		}
		return m.showFile("last.log · "+sel.Name, sel.LastLog, screenHome)
	case "a":
		if m.opt.AWSConfigPath == "" {
			m.status = "no infra-pilot.aws.yaml next to the config: real AWS is not available"
			return m, nil
		}
		m.aws = !m.aws
	case "r":
		return m, m.loadApps()
	}
	return m, nil
}

func (m Model) selected() *App {
	if m.cursor < 0 || m.cursor >= len(m.apps) {
		return nil
	}
	return &m.apps[m.cursor]
}

// approvalKey: `a` opens the confirm prompt, where only a typed "yes" + Enter approves.
// `r`/`n` reject. Nothing else (and no default) approves.
func (m Model) approvalKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	key := k.String()
	req := m.approval.req
	if m.confirming {
		switch key {
		case "esc":
			m.confirming = false
			m.input.Blur()
			return m, nil
		case "enter":
			if strings.TrimSpace(m.input.Value()) != "yes" { // exactly "yes", as at the terminal prompt
				m.status = "type yes to approve, or Esc to go back"
				return m, nil
			}
			if req.Blocked { // never reached (the pipeline refuses first); kept as a second guard
				return m.decide(false)
			}
			return m.decide(true)
		}
		var cmd tea.Cmd
		m.input, cmd = m.input.Update(k)
		return m, cmd
	}
	switch key {
	case "a", "y":
		if req.Blocked {
			m.status = "this plan is blocked by the checks and cannot be approved"
			return m, nil
		}
		m.confirming = true
		m.status = ""
		m.input.SetValue("")
		m.input.Placeholder = "yes"
		m.input.Focus()
		return m, textinput.Blink
	case "r", "n":
		return m.decide(false)
	case "o":
		m.open(req.ReviewPath)
	case "l": // viewers never approve: the decision stays pending on this screen
		return m.openLog(screenApproval), nil
	case "p":
		if req.HasPlan {
			return m, m.planCmd()
		}
	case "c":
		if req.HasPlan {
			return m.openCode(), nil
		}
	}
	return m, nil
}

func (m Model) decide(ok bool) (tea.Model, tea.Cmd) {
	m.approval.reply <- ok
	m.approval, m.confirming = nil, false
	m.input.Blur()
	m.status = ""
	if !ok {
		m.status = "rejected: the plan will not be applied"
	}
	m.screen = screenRun
	return m, nil
}

func (m *Model) open(path string) {
	if m.opt.Open == nil || path == "" {
		return
	}
	if err := m.opt.Open(path); err != nil {
		m.status = "open: " + err.Error()
	} else {
		m.status = "opened " + path
	}
}

// showFile shows a log file (its last maxLogLines lines) at the end.
func (m Model) showFile(title, path string, back screen) (tea.Model, tea.Cmd) {
	if path == "" {
		m.status = "no log file"
		return m, nil
	}
	b, err := os.ReadFile(path) // #nosec G304 -- file of a run directory opened in the viewer
	if err != nil {
		m.status = "log: " + err.Error()
		return m, nil
	}
	lines := splitLines(string(b))
	if len(lines) > maxLogLines {
		lines = lines[len(lines)-maxLogLines:]
	}
	m.pg.open(pagerDetail, title, path, "", strings.Join(lines, "\n"), back)
	m.status, m.screen = "", screenPager
	return m, nil
}

// openPager shows text in the full-screen viewer; it returns to the current screen.
func (m *Model) openPager(kind pagerKind, title, path, note, text string) {
	back := m.screen
	if back == screenPager {
		back = m.pg.back
	}
	m.pg.open(kind, title, path, note, text, back)
	m.status, m.screen = "", screenPager
}

// openLog shows the run's output (live while the run goes on) with the path of last.log.
func (m Model) openLog(back screen) Model {
	m.files = m.locate()
	title := "Run log · " + m.files.App
	if m.files.RunID != "" {
		title += " run " + m.files.RunID
	}
	m.pg.open(pagerLog, title, m.files.Log, "", strings.Join(m.logs, "\n"), back)
	if m.files.Log != "" {
		m.pg.note = "full detail (Terraform, Docker, tool output) in last.log · tab shows it here"
	}
	m.status, m.screen = "", screenPager
	return m
}

// planCmd opens the plan (plan.txt, else rendered from plan.json) in the viewer.
func (m *Model) planCmd() tea.Cmd {
	m.files = m.locate()
	m.status = "reading the plan…"
	return m.loadPlan(m.files, m.screen)
}

// openCode shows the generated Terraform (main.tf first) in the viewer.
func (m Model) openCode() Model {
	m.files = m.locate()
	if len(m.files.TF) == 0 {
		m.status = "no Terraform code in " + m.rel(m.files.TFDir)
		return m
	}
	text, err := m.codeText(m.files.TF)
	if err != nil {
		m.status = "code: " + err.Error()
		return m
	}
	names := make([]string, len(m.files.TF))
	for i, p := range m.files.TF {
		names[i] = filepath.Base(p)
	}
	m.openPager(pagerCode, "Terraform · "+m.files.App+" · "+strings.Join(names, ", "), m.files.TF[0], "", text)
	return m
}

// pagerKey handles the full-screen viewer: scrolling, / search, tab (run log <-> last.log),
// q/esc back. Nothing here approves.
func (m Model) pagerKey(k tea.KeyMsg) (tea.Model, tea.Cmd) {
	key := k.String()
	p := &m.pg
	if p.searching {
		switch key {
		case "esc":
			p.searching = false
			p.search.Blur()
		case "enter":
			p.searching = false
			p.search.Blur()
			p.find(strings.TrimSpace(p.search.Value()))
		default:
			var cmd tea.Cmd
			p.search, cmd = p.search.Update(k)
			return m, cmd
		}
		return m, nil
	}
	switch key {
	case "q", "esc", "enter":
		return m.closePager(), nil
	case "l":
		if p.kind == pagerLog || p.kind == pagerDetail {
			return m.closePager(), nil
		}
	case "p":
		if p.kind == pagerPlan {
			return m.closePager(), nil
		}
	case "c":
		if p.kind == pagerCode {
			return m.closePager(), nil
		}
	case "tab":
		switch {
		case p.kind == pagerLog && p.path != "":
			return m.showFile("last.log · "+m.files.App+" (full detail)", p.path, p.back)
		case p.kind == pagerDetail && p.back != screenHome:
			return m.openLog(p.back), nil
		}
	case "/":
		p.searching = true
		p.search.SetValue("")
		p.search.Focus()
		return m, textinput.Blink
	case "n":
		p.step(1)
	case "N":
		p.step(-1)
	default:
		p.pane.key(key)
	}
	return m, nil
}

func (m Model) closePager() Model {
	m.screen = m.pg.back
	m.pg.searching = false
	m.pg.search.Blur()
	if m.screen == screenRun && m.log.follow {
		m.log.vp.GotoBottom()
	}
	return m
}

func expandHome(p string) string {
	if rest, ok := strings.CutPrefix(p, "~/"); ok {
		if h, err := os.UserHomeDir(); err == nil {
			return filepath.Join(h, rest)
		}
	}
	return p
}

// firstLine keeps the raw first line (no trimming, unlike the error summaries elsewhere).
func firstLine(s string) string { return term.FirstLineRaw(s) }
