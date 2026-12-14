package main

import (
	"fmt"
	"strings"
	"testing"
	"unicode"

	"infra-pilot/internal/spec"
)

// appNameRule is the documented rule for --app, written out without a regular expression: 2-40
// characters, lowercase letters, digits and hyphens, starting with a letter and not ending with a
// hyphen.
func appNameRule(name string) bool {
	if len(name) < 2 || len(name) > 40 || name[0] < 'a' || name[0] > 'z' || name[len(name)-1] == '-' {
		return false
	}
	for _, r := range name {
		if (r < 'a' || r > 'z') && (r < '0' || r > '9') && r != '-' {
			return false
		}
	}
	return true
}

// FuzzValidAppName: an app name accepted on the command line follows the documented rule, can
// never name another directory ('/', '..') or carry whitespace, and is accepted exactly when the
// deploy spec's DNS-name rule accepts it. appNameFromDir only ever yields lowercase letters,
// digits and single inner hyphens.
func FuzzValidAppName(f *testing.F) {
	for _, s := range []string{"shop", "bos-v1-5", "a1", "a", "ab", "a-", "-ab", "1ab", "Shop", "../../x", "a/b", "a..b", "a b",
		"a\tb", "shop\n", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "a--b", "Kelvin", "ﬀ", ""} {
		f.Add(s)
	}
	f.Fuzz(func(t *testing.T, name string) {
		err := validAppName(name)
		if (err == nil) != appNameRule(name) {
			t.Fatalf("validAppName(%q) = %v, documented rule says %v", name, err, appNameRule(name))
		}
		if err == nil && (strings.Contains(name, "/") || strings.Contains(name, "..") || strings.IndexFunc(name, unicode.IsSpace) >= 0) {
			t.Fatalf("validAppName accepted %q", name)
		}
		s := &spec.Spec{App: name}
		specRejects := strings.Contains(fmt.Sprint(s.Validate()), fmt.Sprintf("app %q must be", name))
		if specRejects != (err != nil) {
			t.Fatalf("--app %q: command line error %v, spec rejects it: %v", name, err, specRejects)
		}

		d := appNameFromDir(name)
		if strings.HasPrefix(d, "-") || strings.HasSuffix(d, "-") || strings.Contains(d, "--") {
			t.Fatalf("appNameFromDir(%q) = %q", name, d)
		}
		for _, r := range d {
			if (r < 'a' || r > 'z') && (r < '0' || r > '9') && r != '-' {
				t.Fatalf("appNameFromDir(%q) = %q has %q", name, d, r)
			}
		}
	})
}
