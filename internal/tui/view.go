package tui

import (
	"fmt"
	"path/filepath"
	"strings"
	"time"

	"github.com/charmbracelet/lipgloss"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/term"
)

var (
	sTitle  = lipgloss.NewStyle().Bold(true)
	sDim    = lipgloss.NewStyle().Foreground(lipgloss.Color("8"))
	sOK     = lipgloss.NewStyle().Foreground(lipgloss.Color("2"))
	sBad    = lipgloss.NewStyle().Foreground(lipgloss.Color("1"))
	sWarn   = lipgloss.NewStyle().Foreground(lipgloss.Color("3"))
	sSel    = lipgloss.NewStyle().Reverse(true)
	sAWS    = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("15")).Background(lipgloss.Color("1")).Padding(0, 1)
	sLocal  = lipgloss.NewStyle().Bold(true).Foreground(lipgloss.Color("0")).Background(lipgloss.Color("2")).Padding(0, 1)
	sKeys   = lipgloss.NewStyle().Foreground(lipgloss.Color("6"))
	sHeader = lipgloss.NewStyle().Bold(true).Underline(true)
)

func (m Model) View() string {
	var body string
	switch m.screen {
	case screenHome:
		body = m.homeView()
	case screenInput:
		body = m.inputView()
	case screenRun:
		body = m.runView()
	case screenApproval:
		body = m.approvalView()
	case screenResult:
		body = m.resultView()
	case screenDecide:
		body = m.decideView()
	case screenPager:
		body = m.pagerView()
	}
	if m.status != "" {
		body += "\n" + sWarn.Render(m.status)
	}
	return body
}

// modeBadge shows, on every screen, whether commands go to the local emulators or real AWS.
func (m Model) modeBadge(aws bool) string {
	if aws {
		return sAWS.Render("REAL AWS · " + filepath.Base(m.opt.AWSConfigPath) + " · creates billable resources")
	}
	if m.opt.Single && m.opt.RealAWS { // e.g. --config infra-pilot.final-runs.yaml (14 Dec: shown as emulators)
		return sAWS.Render("REAL AWS · " + filepath.Base(m.opt.ConfigPath) + " · creates billable resources")
	}
	return sLocal.Render("LOCAL EMULATORS · " + filepath.Base(m.opt.ConfigPath))
}

func keys(k ...string) string { return sKeys.Render(strings.Join(k, " · ")) }

func (m Model) homeView() string {
	var b strings.Builder
	b.WriteString(sTitle.Render("infra-pilot") + "  " + m.modeBadge(m.aws) + "\n\n")
	if len(m.apps) == 0 {
		b.WriteString(sDim.Render("  No deployments yet. Press n to deploy a repository.") + "\n")
	} else {
		w := max(12, m.width-2-24-26-2)
		b.WriteString(sHeader.Render(fmt.Sprintf("  %-24s %-26s %s", "APP", "TARGET", "LAST RUN")) + "\n")
		for i, a := range m.apps {
			target := a.Target
			if target == "" {
				target = "–"
			}
			line := fmt.Sprintf("  %-24s %-26s %s", trunc(a.Name, 24), trunc(target, 26), trunc(outcomeText(a), w))
			if i == m.cursor {
				line = sSel.Render(line)
			} else {
				line = outcomeStyle(a.Outcome).Render(line)
			}
			b.WriteString(line + "\n")
			if a.Endpoint != "" {
				b.WriteString(sDim.Render(fmt.Sprintf("  %-24s endpoint %s", "", a.Endpoint)) + "\n")
			}
		}
	}
	b.WriteString("\n" + keys("↑↓ select", "enter/d deploy", "n new from repo", "x destroy", "t triage", "o review", "l log", "a toggle real AWS", "r refresh", "q quit"))
	return b.String()
}

func outcomeText(a App) string {
	if a.Outcome == "" {
		return "never run"
	}
	s := glyph(a.Outcome) + " " + a.Outcome
	if a.RunKind == "destroy" && a.Outcome != "destroyed" && a.Outcome != pipeline.OutcomeNothingToDestroy {
		s += " (destroy)"
	}
	if !a.Started.IsZero() {
		s += " · " + ago(a.Started)
	}
	return s
}

func glyph(outcome string) string {
	switch {
	case outcome == "deployed and healthy" || outcome == "cluster ready" || outcome == pipeline.OutcomeUpToDate:
		return "✓"
	case outcome == "destroyed" || outcome == pipeline.OutcomeNothingToDestroy:
		return "–"
	case outcome == "awaiting approval":
		return "…"
	case strings.Contains(outcome, "stopped by user"):
		return "■"
	default:
		return "✗"
	}
}

func outcomeStyle(outcome string) lipgloss.Style {
	switch glyph(outcome) {
	case "✓":
		return sOK
	case "…", "■":
		return sWarn
	case "✗":
		if outcome == "" {
			return sDim
		}
		return sBad
	}
	return sDim
}

func ago(t time.Time) string {
	d := time.Since(t)
	switch {
	case d < time.Minute:
		return "just now"
	case d < time.Hour:
		return fmt.Sprintf("%dm ago", int(d.Minutes()))
	case d < 48*time.Hour:
		return fmt.Sprintf("%dh ago", int(d.Hours()))
	}
	return fmt.Sprintf("%dd ago", int(d.Hours()/24))
}

func (m Model) inputView() string {
	return sTitle.Render("Deploy a repository") + "  " + m.modeBadge(m.aws) + "\n\n" +
		"  Repository path or app name:\n  " + m.input.View() + "\n\n" + keys("enter deploy", "esc back")
}

func (m Model) runHeader() string {
	verb := "deploy"
	if m.job != nil {
		verb = string(m.job.req.Action)
	}
	h := sTitle.Render(fmt.Sprintf("infra-pilot · %s %s", verb, m.runApp)) + "  " + m.modeBadge(m.job != nil && m.job.req.AWS)
	if m.runID != "" {
		h += sDim.Render("  run " + m.runID)
	}
	return h
}

func (m Model) runView() string {
	var b strings.Builder
	b.WriteString(m.runHeader() + "\n")
	if m.fix != "" {
		b.WriteString(sWarn.Render("↻ "+m.fix) + "\n")
	}
	b.WriteString("\n")
	rows := m.rows
	if n := m.stageLines(); len(rows) > n {
		rows = rows[len(rows)-n:]
	}
	for _, r := range rows {
		b.WriteString(m.stageRowView(r) + "\n")
	}
	if len(m.rows) == 0 {
		b.WriteString(sDim.Render("  starting…") + "\n")
	}
	b.WriteString(m.logRule() + "\n")
	b.WriteString(m.log.vp.View() + "\n")
	k := []string{"↑↓ PgUp PgDn Home End / wheel scroll", "l full-screen log"}
	if m.stopping {
		b.WriteString(sWarn.Render("■ "+stoppingText) + "\n")
		k = append(k, "Q force-kill (may leave the state locked)")
	} else if m.running {
		k = append(k, "q stop run")
	} else {
		k = append(k, "q quit")
	}
	b.WriteString(keys(k...))
	return b.String()
}

// logRule separates the stages from the log pane: line count, and the paused hint while the
// pane does not follow the tail.
func (m Model) logRule() string {
	label := fmt.Sprintf("─ log · %d line(s) ", len(m.logs))
	hint := ""
	if h := m.log.hint(); h != "" {
		hint = " " + h + " "
	}
	fill := max(3, m.width-2-lipgloss.Width(label)-lipgloss.Width(hint))
	return sDim.Render(label+strings.Repeat("─", fill)) + sWarn.Render(hint)
}

// pagerView is the full-screen viewer: title, the file it shows (as a link), the text, the
// position and the keys.
func (m Model) pagerView() string {
	p := m.pg
	var b strings.Builder
	b.WriteString(sTitle.Render(p.title) + "\n")
	link := fileURL(p.path)
	if lipgloss.Width(link) > m.width { // a cut link is a broken one: link the short path instead
		link = hyperlink(link, m.rel(p.path))
	}
	b.WriteString(sDim.Render(link) + "\n")
	b.WriteString(p.pane.vp.View() + "\n")
	vp := p.pane.vp
	pos := "empty"
	if n := vp.TotalLineCount(); n > 0 {
		pos = fmt.Sprintf("lines %d–%d of %d · %d%%", vp.YOffset+1, min(n, vp.YOffset+vp.Height), n, int(vp.ScrollPercent()*100))
	}
	info := []string{pos}
	if p.note != "" {
		info = append(info, p.note)
	}
	if p.kind == pagerLog || p.kind == pagerDetail {
		if h := p.pane.hint(); h != "" {
			info = append(info, sWarn.Render(h))
		}
	}
	if si := p.searchInfo(); si != "" {
		info = append(info, si)
	}
	if p.searching {
		b.WriteString(p.search.View() + "\n")
		b.WriteString(keys("enter search", "esc cancel"))
		return b.String()
	}
	b.WriteString(sDim.Render(strings.Join(info, " · ")) + "\n")
	k := []string{"↑↓ PgUp PgDn Home End ←→ / wheel scroll", "/ search"}
	switch {
	case p.kind == pagerLog && p.path != "":
		k = append(k, "tab full last.log")
	case p.kind == pagerDetail && p.back != screenHome:
		k = append(k, "tab run output")
	}
	k = append(k, "q/esc back")
	b.WriteString(keys(k...))
	return b.String()
}

// filesView lists where the run's files are: the Terraform code, the plan, the review and the
// log, each with its key and a clickable file:// link (on the next line when it does not fit).
func (m Model) filesView(withPlan bool) string {
	f := m.files
	var b strings.Builder
	row := func(k, label, shown, path, extra string) {
		head := fmt.Sprintf("  %s %-9s ", sKeys.Render(fmt.Sprintf("[%s]", k)), label)
		link := sDim.Render(fileURL(path))
		one := head + link + extra
		if lipgloss.Width(one) <= m.width {
			b.WriteString(one + "\n")
			return
		}
		b.WriteString(head + hyperlink(fileURL(path), shown) + extra + "\n")
		b.WriteString("      " + link + "\n")
	}
	if withPlan && len(f.TF) > 0 {
		extra := ""
		if len(f.TF) > 1 {
			var names []string
			for _, p := range f.TF[1:] {
				names = append(names, filepath.Base(p))
			}
			extra = sDim.Render("  + " + strings.Join(names, ", "))
		}
		row("c", "Terraform", m.rel(f.TF[0]), f.TF[0], extra)
	}
	if withPlan && f.Plan != "" {
		switch {
		case f.PlanOK:
			row("p", "Plan", m.rel(f.Plan), f.Plan, "")
		case f.PlanJSON:
			row("p", "Plan", m.rel(f.Plan), f.Plan, sDim.Render("  (not written: p renders it from plan.json)"))
		}
	}
	if f.Review != "" {
		row("o", "Review", m.rel(f.Review), f.Review, sDim.Render("  (o opens it in the browser)"))
	}
	if f.Log != "" {
		row("l", "Log", m.rel(f.Log), f.Log, sDim.Render("  (l shows the run log)"))
	}
	return b.String()
}

func (m Model) stageRowView(r stageRow) string {
	if r.marker != "" {
		return sWarn.Render("  " + r.marker)
	}
	mark, st := "✓", sOK
	dur := r.dur
	switch r.status {
	case "running":
		mark, st, dur = m.spin.View(), sWarn, time.Since(r.start)
	case "failed", "blocked":
		mark, st = "✗", sBad
	case "skipped":
		mark, st = "–", sDim
	case "stopped":
		mark, st = "■", sWarn
	}
	detail := firstLine(r.detail)
	w := max(10, m.width-36)
	return fmt.Sprintf("  %s %-9s %-8s %6s  %s", st.Render(mark), r.name, st.Render(r.status), dur.Round(time.Second), sDim.Render(trunc(detail, w)))
}

func (m Model) approvalView() string {
	req := m.approval.req
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f+"\n", a...) }
	action := "APPLY this plan"
	switch req.Verb {
	case "destroy":
		action = "DESTROY this deployment"
	case approval.VerbRunbook:
		action = "RUN this runbook"
	case approval.VerbFault:
		action = "INJECT this demo fault"
	}
	b.WriteString(m.runHeader() + "\n\n")
	b.WriteString(sTitle.Render(fmt.Sprintf("Approval required: %s", action)) + "\n")
	w("  %s  %s", sTitle.Render(fmt.Sprintf("%s · %s · %s", req.App, req.Environment, req.Target)), sDim.Render("run "+req.RunID))
	if !req.HasPlan && (req.Verb == approval.VerbRunbook || req.Verb == approval.VerbFault) {
		// An operational action has no plan, checks or review: show the proposal itself.
		b.WriteString(req.Summary + "\n")
		if m.confirming {
			b.WriteString(sTitle.Render("  Type yes and press Enter to run it:") + " " + m.input.View() + "\n\n" + keys("enter confirm", "esc back"))
		} else {
			b.WriteString(keys("a approve (then type yes)", "r reject", "l log", "q stop run"))
		}
		return b.String()
	}
	if req.Reason != "" {
		w("%s", sWarn.Render("  This self-healing fix needs your approval: "+req.Reason))
	}
	w("")
	if req.HasPlan {
		p := req.Plan
		w("  Plan     +%d to create · %d change · %s%s", p.Create, p.Update, colorIf(p.Delete > 0, sBad, fmt.Sprintf("%d to delete", p.Delete)),
			colorIf(p.Replace > 0, sWarn, fmt.Sprintf(" · %d to replace", p.Replace)))
		for i, c := range p.Risky {
			if i == 5 {
				w("           … %d more destructive change(s) in the review", len(p.Risky)-5)
				break
			}
			w("           %s", sBad.Render(fmt.Sprintf("⚠ %s %v", c.Address, c.Actions)))
		}
	}
	verified := ""
	if req.Verified > 0 {
		verified = fmt.Sprintf(" · %d verified false positive", req.Verified)
	}
	w("  Checks   %s · %d accepted (risk register)%s · %d advisory", colorIf(req.Blocking > 0, sBad, fmt.Sprintf("%d blocking", req.Blocking)), req.Accepted, verified, req.Advisory)
	if req.Risk != "" {
		w("  AI       %s risk · %s", riskStyle(req.Risk).Render(req.Risk), req.Recommend)
		for i, c := range req.Concerns {
			bullet := sDim.Render("•")
			if i < len(req.ConcernSeverity) && !strings.EqualFold(req.ConcernSeverity[i], "low") {
				bullet = riskStyle(req.ConcernSeverity[i]).Render("•")
			}
			for j, l := range term.Wrap(c, max(20, min(100, m.width-15)), 3) {
				if j == 0 {
					w("           %s %s", bullet, l)
				} else {
					w("             %s", l)
				}
			}
		}
	}
	if req.Cost != "" {
		w("  Cost     %s", req.Cost)
	}
	w("")
	if fv := m.filesView(req.HasPlan); fv != "" {
		b.WriteString(fv)
	} else {
		w("  Review   %s", sDim.Render(fileURL(req.ReviewPath)))
	}
	w("")
	view := []string{"l log"}
	if req.HasPlan {
		view = append(view, "p plan", "c code")
	}
	view = append(view, "o review in browser")
	switch {
	case req.Blocked:
		b.WriteString(sBad.Render("  BLOCKED by the checks: this plan cannot be approved.") + "\n\n" + keys(append(append([]string{"r reject"}, view...), "q stop run")...))
	case m.confirming && req.Question != "":
		q := sTitle.Render("  " + strings.TrimSuffix(strings.TrimSpace(req.Question), "›"))
		if req.Verb == "destroy" {
			q = sBad.Bold(true).Render("  " + strings.TrimSuffix(strings.TrimSpace(req.Question), "›"))
		}
		b.WriteString(q + "› " + m.input.View() + "\n" + sDim.Render("  type yes and press Enter; anything else does not approve") + "\n\n" + keys("enter confirm", "esc back"))
	case m.confirming:
		verb := "apply this plan"
		if req.Verb == "destroy" {
			verb = "DESTROY this deployment"
		}
		b.WriteString(sTitle.Render(fmt.Sprintf("  Type yes and press Enter to %s:", verb)) + " " + m.input.View() + "\n\n" + keys("enter confirm", "esc back"))
	default:
		b.WriteString(keys(append(append([]string{"a approve (then type yes)", "r reject"}, view...), "q stop run")...))
	}
	return b.String()
}

func colorIf(cond bool, st lipgloss.Style, s string) string {
	if cond {
		return st.Render(s)
	}
	return s
}

func riskStyle(risk string) lipgloss.Style {
	switch strings.ToLower(risk) {
	case "low":
		return sOK
	case "medium":
		return sWarn
	}
	return sBad
}

func (m Model) resultView() string {
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f+"\n", a...) }
	b.WriteString(m.runHeader() + "\n\n")
	r := m.result
	useBox := r != nil && r.RunKind != "triage" // deploy, apply, destroy: the result box
	if useBox {
		box := *r
		if box.App == "" {
			box.App = m.runApp
		}
		if box.Err == "" && m.err != nil {
			box.Err = m.err.Error()
		}
		flags := ""
		if m.job != nil && m.job.req.AWS {
			flags = " --aws"
		}
		b.WriteString(pipeline.ResultBox(&box, pipeline.BoxOptions{Elapsed: m.elapsed, Log: m.logPath, Flags: flags, Style: term.Style{On: m.opt.Color}}))
	}
	switch {
	case useBox:
	case m.err == nil && r != nil:
		b.WriteString(sOK.Render(fmt.Sprintf("✔ %s %s", m.runApp, r.Outcome)) + "\n")
	case m.err == nil:
		b.WriteString(sOK.Render("✔ "+m.runApp+" done") + "\n")
	default:
		b.WriteString(sBad.Render("✗ "+firstLine(m.err.Error())) + "\n")
	}
	if r != nil && len(r.Health) > 0 {
		w("")
		b.WriteString(sHeader.Render(fmt.Sprintf("  %-6s %-28s %-8s %s", "CHECK", "SERVICE / ROUTE", "RUNNING", "URL · DETAIL")) + "\n")
		for _, c := range r.Health {
			mark, st := "OK", sOK
			if c.Skipped {
				mark, st = "SKIP", sDim
			} else if !c.OK {
				mark, st = "FAIL", sBad
			}
			detail := strings.TrimSpace(c.URL + " " + c.Detail)
			w("  %s %-28s %-8s %s", st.Render(fmt.Sprintf("%-6s", mark)), trunc(c.Service, 28), c.Running, trunc(detail, max(20, m.width-48)))
		}
	}
	if eps := endpoints(r); !useBox && len(eps) > 0 {
		w("")
		w("  Endpoints  %s", strings.Join(eps, "  "))
	}
	w("")
	hasPlan := len(m.files.TF) > 0 && (m.files.PlanOK || m.files.PlanJSON)
	b.WriteString(m.filesView(hasPlan))
	if r != nil && r.Review != "" && m.files.Review == "" {
		w("  Review     %s", sDim.Render(fileURL(r.Review)))
	}
	if !useBox && r != nil && r.Diagnosis != "" {
		w("  Diagnosis  %s", sDim.Render(fileURL(r.Diagnosis)))
	}
	w("")
	k := []string{"enter home", "l log"}
	if m.opt.Single {
		k = []string{"enter exit", "l log"}
	}
	if hasPlan {
		k = append(k, "p plan", "c code")
	}
	if (r != nil && r.Review != "") || m.files.Review != "" {
		k = append(k, "o review")
	}
	if r != nil && r.Diagnosis != "" {
		k = append(k, "g diagnosis")
	}
	b.WriteString(keys(append(k, "q quit")...))
	return b.String()
}

func trunc(s string, n int) string {
	if n <= 1 || lipgloss.Width(s) <= n {
		return s
	}
	r := []rune(s)
	if len(r) > n-1 {
		r = r[:n-1]
	}
	return string(r) + "…"
}

func endpoints(r *pipeline.Result) []string {
	if r == nil {
		return nil
	}
	return r.Endpoints()
}

// decideView asks what to do with what a stopped apply created: keep (k) or destroy (d, then
// type destroy + Enter).
func (m Model) decideView() string {
	info := m.decision.info
	var b strings.Builder
	w := func(f string, a ...any) { fmt.Fprintf(&b, f+"\n", a...) }
	b.WriteString(m.runHeader() + "\n\n")
	b.WriteString(sWarn.Bold(true).Render(fmt.Sprintf("Apply stopped. %d of %d resources were created.", len(info.Created), info.Planned)) + "\n")
	w("  %s", sDim.Render("Terraform finished the changes in flight and saved the state; run "+info.RunID+" · "+info.Cloud))
	w("")
	w("  %s", sTitle.Render(fmt.Sprintf("Created before the stop (%d)", len(info.Created))))
	room := max(3, m.height-18)
	for i, a := range info.Created {
		if i == room {
			w("    %s", sDim.Render(fmt.Sprintf("… %d more (terraform state list)", len(info.Created)-room)))
			break
		}
		w("    • %s", trunc(a, max(20, m.width-8)))
	}
	if len(info.Created) == 0 {
		w("    %s", sDim.Render("none of the planned resources"))
	}
	if n := info.Earlier(); n > 0 {
		w("  %s", sWarn.Render(fmt.Sprintf("Destroy removes the whole deployment: all %d resource(s) in the state, including %d from earlier deploys.", len(info.InState), n)))
	}
	w("")
	w("  %s  leave them running (they may cost money) · resume: infra-pilot deploy %s%s · remove later: infra-pilot destroy %s%s",
		sTitle.Render("keep   "), info.App, info.Flags, info.App, info.Flags)
	w("  %s  plan the removal of %s now (it must only delete), then destroy it", sBad.Bold(true).Render("destroy"), info.App)
	w("")
	if m.confirming {
		b.WriteString(sBad.Bold(true).Render("  Type destroy and press Enter to remove them:") + " " + m.input.View() + "\n" +
			sDim.Render("  anything else does not destroy") + "\n\n" + keys("enter confirm", "esc back"))
		return b.String()
	}
	b.WriteString(sTitle.Render("  Keep them, or destroy them? [keep / destroy] ›") + "\n\n")
	b.WriteString(keys("k keep", "d destroy (then type destroy)", "l log", "q stop (keeps them)"))
	return b.String()
}
