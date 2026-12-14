// Package term holds the small terminal helpers of the concise CLI output: colour that is
// switched on only for a real terminal (and never with NO_COLOR or TERM=dumb), word wrapping,
// visible-width padding and rules. With colour off every helper returns plain text, so
// logs, pipes and tests see the same content without escape codes.
package term

import (
	"io"
	"os"
	"regexp"
	"strings"

	"github.com/mattn/go-runewidth"
)

// Style colours text when On.
type Style struct{ On bool }

const reset = "\x1b[0m"

func (s Style) wrap(code, t string) string {
	if !s.On || t == "" {
		return t
	}
	return "\x1b[" + code + "m" + t + reset
}

func (s Style) Green(t string) string  { return s.wrap("32", t) }
func (s Style) Red(t string) string    { return s.wrap("31", t) }
func (s Style) Yellow(t string) string { return s.wrap("33", t) }
func (s Style) Cyan(t string) string   { return s.wrap("36", t) }
func (s Style) Dim(t string) string    { return s.wrap("2", t) }
func (s Style) Bold(t string) string   { return s.wrap("1", t) }

// Risk colours an AI risk level: low green, medium yellow, anything else red.
func (s Style) Risk(level, t string) string {
	switch strings.ToLower(level) {
	case "low":
		return s.Green(t)
	case "medium":
		return s.Yellow(t)
	}
	return s.Red(t)
}

// Mark returns the coloured stage/phase mark for a status.
func (s Style) Mark(status string) string {
	switch status {
	case "failed", "blocked", "still-blocked":
		return s.Red("✗")
	case "skipped":
		return s.Dim("–")
	case "stopped": // stopped by the engineer (apply interrupted safely)
		return s.Yellow("■")
	}
	return s.Green("✓")
}

// Environment lookups (replaced in tests).
var (
	getenv     = os.Getenv
	isTerminal = func(f *os.File) bool {
		st, err := f.Stat()
		return err == nil && st.Mode()&os.ModeCharDevice != 0
	}
)

// IsTTY reports whether w is an interactive terminal.
func IsTTY(w io.Writer) bool {
	f, ok := w.(*os.File)
	return ok && isTerminal(f)
}

// ColorEnabled reports whether output to w may be coloured: a real terminal, NO_COLOR unset
// (https://no-color.org) and TERM not "dumb".
func ColorEnabled(w io.Writer) bool {
	if getenv("NO_COLOR") != "" || getenv("TERM") == "dumb" {
		return false
	}
	return IsTTY(w)
}

// LiveEnabled reports whether lines may be redrawn in place on w (spinners): a real terminal
// that is not TERM=dumb.
func LiveEnabled(w io.Writer) bool { return getenv("TERM") != "dumb" && IsTTY(w) }

var ansiRE = regexp.MustCompile("\x1b\\[[0-9;]*[A-Za-z]")

// Strip removes ANSI escape sequences.
func Strip(s string) string { return ansiRE.ReplaceAllString(s, "") }

// Width is the number of terminal cells s occupies (escape sequences excluded).
func Width(s string) int { return runewidth.StringWidth(Strip(s)) }

// PadRight pads s with spaces to n visible cells.
func PadRight(s string, n int) string {
	if w := Width(s); w < n {
		return s + strings.Repeat(" ", n-w)
	}
	return s
}

// PadLeft right-aligns s in n visible cells.
func PadLeft(s string, n int) string {
	if w := Width(s); w < n {
		return strings.Repeat(" ", n-w) + s
	}
	return s
}

// Truncate shortens plain text s to at most n cells, ending with "…" when cut.
func Truncate(s string, n int) string {
	if n <= 1 || runewidth.StringWidth(s) <= n {
		return s
	}
	return runewidth.Truncate(s, n, "…")
}

// Wrap breaks plain text into lines of at most width cells at spaces. At most maxLines lines
// are returned (0: no limit); when text is left over the last line ends with "…" after a
// whole word. A single word longer than width is split (there is no space to break at).
func Wrap(text string, width, maxLines int) []string {
	words := strings.Fields(text)
	if len(words) == 0 || width < 4 {
		return nil
	}
	var lines []string
	cur := ""
	for _, w := range words {
		for runewidth.StringWidth(w) > width { // overlong token (a URL, a path)
			if cur != "" {
				lines, cur = append(lines, cur), ""
			}
			head := runewidth.Truncate(w, width, "")
			lines = append(lines, head)
			w = w[len(head):]
		}
		switch {
		case cur == "":
			cur = w
		case runewidth.StringWidth(cur)+1+runewidth.StringWidth(w) <= width:
			cur += " " + w
		default:
			lines, cur = append(lines, cur), w
		}
	}
	if cur != "" {
		lines = append(lines, cur)
	}
	if maxLines > 0 && len(lines) > maxLines {
		lines = lines[:maxLines]
		last := lines[maxLines-1]
		for runewidth.StringWidth(last)+2 > width { // room for " …"
			i := strings.LastIndexByte(last, ' ')
			if i <= 0 {
				last = runewidth.Truncate(last, width-2, "")
				break
			}
			last = last[:i]
		}
		lines[maxLines-1] = strings.TrimRight(last, " ,;:.") + " …"
	}
	return lines
}

// Rule is a thin horizontal line of n cells.
func Rule(n int) string { return strings.Repeat("─", max(1, n)) }

// FirstLine returns the first line of s after trimming surrounding white space (error summaries).
func FirstLine(s string) string { l, _, _ := strings.Cut(strings.TrimSpace(s), "\n"); return l }

// FirstLineRaw returns the first line of s as is: leading white space and a blank first line are
// kept (for text whose indentation matters).
func FirstLineRaw(s string) string { l, _, _ := strings.Cut(s, "\n"); return l }

// Clip cuts s to its first n bytes followed by suffix when s is longer than n bytes; shorter
// strings are returned unchanged. It counts bytes, not cells (see Truncate for display text).
func Clip(s string, n int, suffix string) string {
	if len(s) <= n {
		return s
	}
	return s[:n] + suffix
}

// ClipRunes keeps the first n-1 runes of s followed by "…" when s has more than n runes (n >= 1).
func ClipRunes(s string, n int) string {
	if r := []rune(s); len(r) > n {
		return string(r[:n-1]) + "…"
	}
	return s
}
