package term

import (
	"os"
	"strings"
	"testing"
	"unicode/utf8"
)

func TestColorEnabled(t *testing.T) {
	oldEnv, oldTTY := getenv, isTerminal
	t.Cleanup(func() { getenv, isTerminal = oldEnv, oldTTY })
	cases := []struct {
		name        string
		tty         bool
		env         map[string]string
		color, live bool
	}{
		{"terminal", true, map[string]string{"TERM": "xterm-256color"}, true, true},
		{"pipe", false, nil, false, false},
		{"NO_COLOR", true, map[string]string{"NO_COLOR": "1"}, false, true},
		{"TERM=dumb", true, map[string]string{"TERM": "dumb"}, false, false},
	}
	for _, c := range cases {
		getenv = func(k string) string { return c.env[k] }
		isTerminal = func(*os.File) bool { return c.tty }
		if got := ColorEnabled(os.Stdout); got != c.color {
			t.Errorf("%s: colour %v, want %v", c.name, got, c.color)
		}
		if got := LiveEnabled(os.Stdout); got != c.live {
			t.Errorf("%s: live %v, want %v", c.name, got, c.live)
		}
	}
	isTerminal = func(*os.File) bool { return true }
	getenv = func(string) string { return "" }
	if ColorEnabled(&strings.Builder{}) {
		t.Error("a non-file writer is never a terminal")
	}
}

func TestStyleOffIsPlain(t *testing.T) {
	off, on := Style{}, Style{On: true}
	if off.Red("x") != "x" || off.Mark("failed") != "✗" || off.Risk("low", "low risk") != "low risk" {
		t.Error("colour off must return plain text")
	}
	if on.Red("x") != "\x1b[31mx\x1b[0m" || Strip(on.Green("✓")) != "✓" || Width(on.Dim("abc")) != 3 {
		t.Error("colour on wraps in escape codes that Strip and Width ignore")
	}
	if on.Risk("medium", "m") != on.Yellow("m") || on.Risk("high", "h") != on.Red("h") || on.Mark("skipped") != on.Dim("–") {
		t.Error("risk and mark colours")
	}
}

func TestWrap(t *testing.T) {
	text := "The scanner profile was empty. The service, the generated Dockerfile and the health path were inferred from the repository layout."
	lines := Wrap(text, 30, 0)
	if strings.Join(lines, " ") != text {
		t.Fatalf("wrapping without a limit must keep every word: %q", lines)
	}
	for _, l := range lines {
		if Width(l) > 30 {
			t.Errorf("line too wide: %q", l)
		}
	}
	lim := Wrap(text, 30, 2)
	if len(lim) != 2 || !strings.HasSuffix(lim[1], " …") || Width(lim[1]) > 30 {
		t.Fatalf("limited wrap: %q", lim)
	}
	words := map[string]bool{}
	for _, w := range strings.Fields(text) {
		words[strings.TrimRight(w, ",.")] = true
	}
	for _, w := range strings.Fields(strings.Join(lim, " ")) {
		if w != "…" && !words[strings.TrimRight(w, ",.")] {
			t.Errorf("word cut in the middle: %q", w)
		}
	}
	long := Wrap("see https://example.com/a/very/long/path/that/does/not/fit ok", 20, 0)
	if !validUTF8(long) || !strings.HasSuffix(long[len(long)-1], "ok") || Width(long[1]) != 20 {
		t.Errorf("overlong token: %q", long)
	}
	if Wrap("  ", 20, 2) != nil || Wrap("ünïcödé wörds ärë fïnë", 8, 0)[0] != "ünïcödé" {
		t.Error("empty and unicode input")
	}
}

func TestPadding(t *testing.T) {
	st := Style{On: true}
	if PadLeft("7s", 5) != "   7s" || PadRight(st.Red("ab"), 4) != st.Red("ab")+"  " || Truncate("abcdef", 4) != "abc…" {
		t.Error("padding and truncation")
	}
	if Width(st.Green("✓ ok")) != 4 || Rule(3) != "───" {
		t.Error("width ignores escape codes; rule")
	}
}

// validUTF8 makes sure wrapping never splits a multi-byte rune.
func validUTF8(lines []string) bool {
	for _, l := range lines {
		if !utf8.ValidString(l) {
			return false
		}
	}
	return true
}

func TestFirstLineAndClip(t *testing.T) {
	for _, c := range [][3]string{
		{"  boom: x\nmore", "boom: x", "  boom: x"},
		{"\n\nsecond", "second", ""},
		{"one", "one", "one"},
	} {
		if got := FirstLine(c[0]); got != c[1] {
			t.Errorf("FirstLine(%q) = %q, want %q", c[0], got, c[1])
		}
		if got := FirstLineRaw(c[0]); got != c[2] {
			t.Errorf("FirstLineRaw(%q) = %q, want %q", c[0], got, c[2])
		}
	}
	if got := Clip("abcdef", 3, "..."); got != "abc..." {
		t.Errorf("Clip: %q", got)
	}
	if got := Clip("abc", 3, "…"); got != "abc" {
		t.Errorf("Clip at the limit: %q", got)
	}
	if got := ClipRunes("héllo wörld", 5); got != "héll…" {
		t.Errorf("ClipRunes: %q", got)
	}
	if got := ClipRunes("héllo", 5); got != "héllo" {
		t.Errorf("ClipRunes at the limit: %q", got)
	}
}
