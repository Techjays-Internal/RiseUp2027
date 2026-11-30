package tui

import (
	"fmt"
	"strings"

	"github.com/charmbracelet/bubbles/textinput"
	"github.com/charmbracelet/bubbles/viewport"
	tea "github.com/charmbracelet/bubbletea"
)

// maxLogLines bounds the run log kept in memory (the full detail is in last.log).
const maxLogLines = 5000

// scrollKey applies the scrolling keys shared by the log pane and the pager. It reports
// whether key was one of them.
func scrollKey(vp *viewport.Model, key string) bool {
	switch key {
	case "up", "k":
		vp.ScrollUp(1)
	case "down", "j":
		vp.ScrollDown(1)
	case "pgup", "b":
		vp.PageUp()
	case "pgdown", " ", "f":
		vp.PageDown()
	case "ctrl+u":
		vp.HalfPageUp()
	case "ctrl+d":
		vp.HalfPageDown()
	case "home", "g":
		vp.GotoTop()
	case "end", "G":
		vp.GotoBottom()
	case "left":
		vp.ScrollLeft(8)
	case "right":
		vp.ScrollRight(8)
	default:
		return false
	}
	return true
}

// logPane is a scrollable viewport that follows the tail of its content until the user scrolls
// up; End (or scrolling back to the bottom) resumes following.
type logPane struct {
	vp     viewport.Model
	follow bool
	unseen int // lines added while not following
}

func newLogPane(w, h int) logPane {
	vp := viewport.New(w, h)
	vp.MouseWheelDelta = 3
	return logPane{vp: vp, follow: true}
}

// set replaces the content: added lines were appended at the end, dropped lines removed from
// the top (the bound on the log). A paused pane keeps the same lines on screen.
func (p *logPane) set(content string, added, dropped int) {
	off := p.vp.YOffset
	p.vp.SetContent(content)
	if p.follow {
		p.vp.GotoBottom()
		return
	}
	p.vp.SetYOffset(off - dropped)
	p.unseen += added
}

// reset clears the pane and follows the tail again.
func (p *logPane) reset(content string) {
	p.vp.SetContent(content)
	p.vp.SetXOffset(0)
	p.follow, p.unseen = true, 0
	p.vp.GotoBottom()
}

// key scrolls on a scrolling key; reports whether it was one.
func (p *logPane) key(k string) bool {
	if !scrollKey(&p.vp, k) {
		return false
	}
	p.sync(k == "end" || k == "G")
	return true
}

// mouse scrolls on the mouse wheel.
func (p *logPane) mouse(msg tea.MouseMsg) {
	p.vp, _ = p.vp.Update(msg)
	p.sync(false)
}

func (p *logPane) sync(end bool) {
	p.follow = end || p.vp.AtBottom()
	if p.follow {
		p.unseen = 0
	}
}

// hint is the "paused" note shown while the pane does not follow the tail.
func (p *logPane) hint() string {
	if p.follow {
		return ""
	}
	if p.unseen > 0 {
		return fmt.Sprintf("paused · ↓ %d new line(s) · End to follow", p.unseen)
	}
	return "paused · End to follow"
}

type pagerKind int

const (
	pagerLog    pagerKind = iota // the run's output (in memory, live)
	pagerDetail                  // a log file (last.log)
	pagerPlan                    // plan.txt
	pagerCode                    // the Terraform code
)

// pager is the full-screen viewer of the log, last.log, the plan and the Terraform code.
type pager struct {
	kind  pagerKind
	title string
	path  string // the file shown (header link); "" for none
	note  string // one dim line under the title (e.g. how the plan was produced)
	lines []string
	pane  logPane
	back  screen

	searching bool
	search    textinput.Model
	query     string
	matches   []int // line numbers
	cur       int
}

func newPager() pager {
	ti := textinput.New()
	ti.Prompt = "/"
	ti.CharLimit = 200
	return pager{pane: newLogPane(100, 25), search: ti}
}

// open shows text, at the end (follow) for logs and at the top otherwise.
func (p *pager) open(kind pagerKind, title, path, note, text string, back screen) {
	p.kind, p.title, p.path, p.note, p.back = kind, title, path, note, back
	p.searching, p.query, p.matches, p.cur = false, "", nil, 0
	p.lines = splitLines(text)
	p.pane.reset(p.render())
	if kind != pagerLog && kind != pagerDetail {
		p.pane.vp.GotoTop()
		p.pane.follow = false
	}
}

// setLines updates the live log while it is shown.
func (p *pager) setLines(lines []string, added, dropped int) {
	p.lines = lines
	p.pane.set(p.render(), added, dropped)
}

func splitLines(s string) []string {
	s = strings.ReplaceAll(strings.ReplaceAll(s, "\r\n", "\n"), "\t", "    ")
	return strings.Split(strings.TrimRight(s, "\n"), "\n")
}

// render joins the lines, marking the current search match.
func (p *pager) render() string {
	if len(p.matches) == 0 {
		return strings.Join(p.lines, "\n")
	}
	ls := append([]string(nil), p.lines...)
	if i := p.matches[p.cur]; i < len(ls) {
		ls[i] = sSel.Render(ls[i])
	}
	return strings.Join(ls, "\n")
}

// find runs the search and jumps to the first match at or below the top of the screen.
func (p *pager) find(q string) {
	p.query, p.matches, p.cur = q, nil, 0
	if q == "" {
		p.pane.vp.SetContent(p.render())
		return
	}
	lq := strings.ToLower(q)
	for i, l := range p.lines {
		if strings.Contains(strings.ToLower(l), lq) {
			p.matches = append(p.matches, i)
		}
	}
	for i, n := range p.matches {
		if n >= p.pane.vp.YOffset {
			p.cur = i
			break
		}
	}
	p.jump()
}

// step moves to the next (+1) or previous (-1) match.
func (p *pager) step(d int) {
	if len(p.matches) == 0 {
		return
	}
	p.cur = (p.cur + d + len(p.matches)) % len(p.matches)
	p.jump()
}

func (p *pager) jump() {
	p.pane.vp.SetContent(p.render())
	if len(p.matches) == 0 {
		return
	}
	p.pane.vp.SetYOffset(max(0, p.matches[p.cur]-2))
	p.pane.sync(false)
}

// searchInfo is the search state for the status line.
func (p *pager) searchInfo() string {
	switch {
	case p.query == "":
		return ""
	case len(p.matches) == 0:
		return fmt.Sprintf("no match for %q", p.query)
	}
	return fmt.Sprintf("%q %d/%d · n next · N previous", p.query, p.cur+1, len(p.matches))
}
