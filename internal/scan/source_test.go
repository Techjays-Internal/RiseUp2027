package scan

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

// TestSourceGolden snapshots the profiles of source-only fixtures.
func TestSourceGolden(t *testing.T) {
	for _, name := range []string{"source-python", "source-node"} {
		p, err := Scan(filepath.Join("testdata", name))
		if err != nil {
			t.Fatal(err)
		}
		got, _ := json.MarshalIndent(p, "", "  ")
		golden := filepath.Join("testdata", name+".golden.json")
		if *update {
			if err := os.WriteFile(golden, append(got, '\n'), 0o644); err != nil {
				t.Fatal(err)
			}
		}
		want, err := os.ReadFile(golden)
		if err != nil {
			t.Fatalf("missing golden (go test ./internal/scan -update): %v", err)
		}
		if strings.TrimSpace(string(got)) != strings.TrimSpace(string(want)) {
			t.Errorf("%s: profile differs from golden:\n%s", name, got)
		}
	}
}

func sourceService(t *testing.T, fixture string) (*Profile, Service) {
	t.Helper()
	p, err := Scan(filepath.Join("testdata", fixture))
	if err != nil {
		t.Fatal(err)
	}
	if len(p.Services) != 1 || p.Services[0].Origin != "source" || p.Services[0].Source == nil {
		t.Fatalf("want exactly one source service, got %+v", p.Services)
	}
	return p, p.Services[0]
}

func TestSourcePython(t *testing.T) {
	p, s := sourceService(t, "source-python")
	src := s.Source
	if src.Language != "python" || src.Framework != "django" || src.RuntimeVersion != "3.12" {
		t.Errorf("language/framework/runtime = %s/%s/%s", src.Language, src.Framework, src.RuntimeVersion)
	}
	if src.Entry != "shop.wsgi:application" {
		t.Errorf("entry = %q", src.Entry)
	}
	if !equalInts(s.Ports, []int{8000}) || !strings.HasPrefix(src.PortEvidence, "framework default") {
		t.Errorf("ports %v evidence %q", s.Ports, src.PortEvidence)
	}
	for _, n := range []string{"DJANGO_SECRET_KEY", "DJANGO_DEBUG", "POSTGRES_DB"} {
		if !contains(s.EnvVarNames, n) {
			t.Errorf("env name %s missing: %v", n, s.EnvVarNames)
		}
	}
	if contains(s.EnvVarNames, "TEST_ONLY_SETTING") {
		t.Error("env names from test code must be ignored")
	}
	if ev := datastoreEvidence(p, "postgres"); !strings.HasPrefix(ev, "shop/settings.py:") && ev != "requirements.txt" {
		t.Errorf("postgres evidence = %q", ev)
	}
}

func TestSourceNode(t *testing.T) {
	p, s := sourceService(t, "source-node")
	src := s.Source
	if src.Framework != "express" || src.RuntimeVersion != ">=22" || src.Entry != "src/server.js" || src.StartCommand != "node src/server.js" {
		t.Errorf("source info = %+v", src)
	}
	if !equalInts(s.Ports, []int{4000}) || src.PortEvidence != "src/server.js:5" {
		t.Errorf("ports %v evidence %q", s.Ports, src.PortEvidence)
	}
	for _, n := range []string{"SESSION_SECRET", "PORT", "MONGODB_URI"} {
		if !contains(s.EnvVarNames, n) {
			t.Errorf("env name %s missing", n)
		}
	}
	if contains(s.EnvVarNames, "TEST_ONLY_FLAG") {
		t.Error("test code must be ignored")
	}
	stores := map[string]bool{}
	for _, d := range p.Datastores {
		stores[d.Engine] = true
	}
	if !stores["mongodb"] || !stores["redis"] {
		t.Errorf("datastores = %v", p.Datastores)
	}
}

// A repository WITH a Dockerfile/compose must not get synthesised source services.
func TestSourceAnalysisOnlyWithoutDefinitions(t *testing.T) {
	p, err := Scan("testdata/sample-app")
	if err != nil {
		t.Fatal(err)
	}
	for _, s := range p.Services {
		if s.Origin == "source" {
			t.Fatalf("unexpected source service %q in a repo with compose/Dockerfiles", s.Name)
		}
	}
}

func TestServiceNames(t *testing.T) {
	cases := []struct{ root, fw, want string }{
		{"/r", "django", "web"},
		{"/r", "", "app"},
		{"/r/backend", "fastapi", "backend"},
		{"/r/a-very-long-directory-name-for-api", "express", "a-very-long-director"},
		{"/r/1api", "gin", "app-1api"},
	}
	for _, c := range cases {
		if got := serviceNameFor(c.root, "/r", c.fw); got != c.want {
			t.Errorf("serviceNameFor(%q, %q) = %q, want %q", c.root, c.fw, got, c.want)
		}
	}
}

func TestFindPort(t *testing.T) {
	cases := map[string]int{
		"app.set('port', process.env.PORT || 8080);":  8080,
		"app.listen(3000)":                            3000,
		`	port = "9090"`:                              9090,
		`r.Run(":7000")`:                              7000,
		"server.port=${PORT:8081}":                    8081,
		`uvicorn.run(app, host="0.0.0.0", port=8001)`: 8001,
		"gunicorn app:app --bind 0.0.0.0:8002":        8002,
		`os.getenv("PORT", "5001")`:                   5001,
		"// app.listen(1234) commented":               0,
		"no port here":                                0,
	}
	for in, want := range cases {
		if got, _ := findPort([]byte(in)); got != want {
			t.Errorf("findPort(%q) = %d, want %d", in, got, want)
		}
	}
}
