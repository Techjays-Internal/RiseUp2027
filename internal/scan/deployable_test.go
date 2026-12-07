package scan

import (
	"errors"
	"os"
	"path/filepath"
	"testing"
)

func write(t *testing.T, dir, rel, body string) {
	t.Helper()
	p := filepath.Join(dir, rel)
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(p, []byte(body), 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestLibraryIsNotDeployable(t *testing.T) {
	dir := t.TempDir()
	write(t, dir, "pyproject.toml", "[project]\nname = \"textstats\"\nrequires-python = \">=3.11\"\n")
	write(t, dir, "textstats/__init__.py", "def words(s):\n    return len(s.split())\n")
	p, err := Scan(dir)
	if err != nil {
		t.Fatal(err)
	}
	if len(p.Services) != 0 {
		t.Fatalf("a library must not become a service: %+v", p.Services)
	}
	err = CheckDeployable(dir, p)
	if !errors.Is(err, ErrNothingToDeploy) {
		t.Fatalf("want ErrNothingToDeploy, got %v", err)
	}
}

func TestDeployableShapes(t *testing.T) {
	cases := map[string]map[string]string{
		"flask app":   {"requirements.txt": "flask\n", "app.py": "from flask import Flask\napp = Flask(__name__)\n"},
		"static site": {"index.html": "<h1>hi</h1>"},
		"public dir":  {"public/index.html": "<h1>hi</h1>"},
		"dockerfile":  {"Dockerfile": "FROM nginx\n"},
	}
	for name, files := range cases {
		dir := t.TempDir()
		for rel, body := range files {
			write(t, dir, rel, body)
		}
		p, err := Scan(dir)
		if err != nil {
			t.Fatal(err)
		}
		if err := CheckDeployable(dir, p); err != nil {
			t.Errorf("%s: %v", name, err)
		}
	}
}

func TestDatastoreOnlyIsNotDeployable(t *testing.T) {
	dir := t.TempDir()
	write(t, dir, "docker-compose.yml", "services:\n  db:\n    image: postgres:16\n")
	p, err := Scan(dir)
	if err != nil {
		t.Fatal(err)
	}
	if err := CheckDeployable(dir, p); !errors.Is(err, ErrNothingToDeploy) {
		t.Fatalf("want ErrNothingToDeploy, got %v", err)
	}
}
