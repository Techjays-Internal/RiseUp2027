package eval

import (
	"os"
	"path/filepath"
	"testing"
)

func TestLoadCases(t *testing.T) {
	dir := t.TempDir()
	write := func(n, s string) {
		if err := os.WriteFile(filepath.Join(dir, n), []byte(s), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	write("b.yaml", "repo: ../x\nservices: [{name: web, public: true}]\nconstraints: {forbidden_targets: ['*:function']}\n")
	write("a.yaml", "name: alpha\nrepo: /abs/repo\n")
	cs, err := LoadCases(dir, nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(cs) != 2 || cs[0].Name != "alpha" || cs[1].Name != "b" || !cs[1].Services[0].Public {
		t.Fatalf("%+v", cs)
	}
	if got := cs[0].RepoPath("/root"); got != "/abs/repo" {
		t.Errorf("abs repo = %s", got)
	}
	if got := cs[1].RepoPath("/root/project"); got != "/root/x" {
		t.Errorf("rel repo = %s", got)
	}
	if only, err := LoadCases(dir, []string{"b"}); err != nil || len(only) != 1 {
		t.Fatalf("only b: %v %v", only, err)
	}
	if _, err := LoadCases(dir, []string{"nope"}); err == nil {
		t.Fatal("unknown case must fail")
	}
	write("c.yaml", "repo: r\nconstraints: {allowed_targets: [aws]}\n")
	if _, err := LoadCases(dir, nil); err == nil {
		t.Fatal("pattern without ':' must fail")
	}
}

// The shipped case files must load and point at test repositories (never internal ones).
func TestShippedCases(t *testing.T) {
	cs, err := LoadCases(filepath.Join("..", "..", "evals", "cases"), nil)
	if err != nil {
		t.Fatal(err)
	}
	if len(cs) < 3 {
		t.Fatalf("only %d cases", len(cs))
	}
	for _, c := range cs {
		if filepath.Base(c.Repo) == "cs-academy-v2" || filepath.Dir(c.Repo) == "." {
			t.Errorf("case %s: repo %s is not a public test repository", c.Name, c.Repo)
		}
	}
}
