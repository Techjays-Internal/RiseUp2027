package scan

// Source analysis: when a repository has no Dockerfile, compose or Kubernetes
// definition, derive how the application runs from its source code and
// dependency manifests. Deterministic, no AI. Environment variable NAMES only.

import (
	"bufio"
	"bytes"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"
)

// sourceExts are the code and config files read for source analysis.
var sourceExts = map[string]string{
	".py": "python", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".ts": "javascript",
	".go": "go", ".java": "java", ".kt": "java", ".properties": "config",
}

const (
	maxSourceFiles = 3000
	maxSourceBytes = 512 << 10
)

// isSourceFile reports whether a file is read by source analysis.
func isSourceFile(name string) bool {
	l := strings.ToLower(name)
	if _, ok := sourceExts[filepath.Ext(l)]; ok {
		return !strings.HasSuffix(l, ".d.ts") && !strings.HasSuffix(l, ".min.js")
	}
	return l == "application.yml" || l == "application.yaml" || l == ".python-version" || l == ".nvmrc" || l == "runtime.txt"
}

// isTestPath excludes test code, so test-only settings do not look like runtime configuration.
func isTestPath(rel string) bool {
	l := strings.ToLower(filepath.ToSlash(rel))
	for _, seg := range strings.Split(l, "/") {
		if seg == "test" || seg == "tests" || seg == "__tests__" || seg == "spec" || seg == "testdata" || seg == "e2e" {
			return true
		}
	}
	base := filepath.Base(l)
	return strings.HasSuffix(base, "_test.go") || strings.HasPrefix(base, "test_") || strings.Contains(base, ".test.") || strings.Contains(base, ".spec.") || strings.HasSuffix(base, "_test.py")
}

var frameworkRules = []struct {
	lang, needle, framework string
	defaultPort             int
}{
	{"python", "django", "django", 8000},
	{"python", "fastapi", "fastapi", 8000},
	{"python", "flask", "flask", 5000},
	{"python", "starlette", "starlette", 8000},
	{"javascript", "\"@nestjs/core\"", "nestjs", 3000},
	{"javascript", "\"next\"", "next", 3000},
	{"javascript", "\"fastify\"", "fastify", 3000},
	{"javascript", "\"koa\"", "koa", 3000},
	{"javascript", "\"express\"", "express", 3000},
	{"go", "github.com/gin-gonic/gin", "gin", 8080},
	{"go", "github.com/labstack/echo", "echo", 8080},
	{"go", "github.com/gofiber/fiber", "fiber", 3000},
	{"java", "spring-boot", "spring-boot", 8080},
	{"java", "quarkus", "quarkus", 8080},
}

var (
	envReadRx = map[string][]*regexp.Regexp{
		"python": {
			regexp.MustCompile(`os\.getenv\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["']`),
			regexp.MustCompile(`os\.environ\.get\(\s*["']([A-Za-z_][A-Za-z0-9_]*)["']`),
			regexp.MustCompile(`os\.environ\[\s*["']([A-Za-z_][A-Za-z0-9_]*)["']\s*\]`),
			regexp.MustCompile(`\benv(?:\.str|\.int|\.bool|\.list|\.db|\.url)?\(\s*["']([A-Z_][A-Z0-9_]*)["']`),
		},
		"javascript": {
			regexp.MustCompile(`process\.env\.([A-Za-z_][A-Za-z0-9_]*)`),
			regexp.MustCompile(`process\.env\[\s*["']([A-Za-z_][A-Za-z0-9_]*)["']\s*\]`),
		},
		"go": {
			regexp.MustCompile(`os\.(?:Getenv|LookupEnv)\(\s*"([A-Za-z_][A-Za-z0-9_]*)"`),
		},
		"java": {
			regexp.MustCompile(`System\.getenv\(\s*"([A-Za-z_][A-Za-z0-9_]*)"`),
		},
		"config": {
			regexp.MustCompile(`\$\{([A-Z_][A-Z0-9_]*)(?::[^}]*)?\}`),
		},
	}
	portRx = []*regexp.Regexp{
		regexp.MustCompile(`PORT[^\n;]*\|\|\s*['"]?(\d{2,5})`),                 // process.env.PORT || 3000
		regexp.MustCompile(`\.listen\(\s*(\d{2,5})\b`),                         // app.listen(3000)
		regexp.MustCompile(`(?i)\bport\s*:?=\s*["'](\d{2,5})["']`),             // port = "8080"
		regexp.MustCompile(`\.Run\(\s*"[^"]*:(\d{2,5})"`),                      // r.Run(":8080")
		regexp.MustCompile(`server\.port\s*[=:]\s*\$?\{?[A-Z_]*:?(\d{2,5})`),   // server.port=8080 / ${PORT:8080}
		regexp.MustCompile(`uvicorn\.run\([^)]*port\s*=\s*(\d{2,5})`),          // uvicorn.run(app, port=8000)
		regexp.MustCompile(`--port[ =](\d{2,5})`),                              // --port 8000
		regexp.MustCompile(`--bind[ =]["']?[\w.]*:(\d{2,5})`),                  // --bind 0.0.0.0:8000
		regexp.MustCompile(`(?i)getenv\(\s*["']PORT["']\s*,\s*["']?(\d{2,5})`), // os.getenv("PORT", "8000")
	}
	sqliteRx       = regexp.MustCompile(`django\.db\.backends\.sqlite3|gorm\.io/driver/sqlite|"sqlite3"|better-sqlite3|sqlite:///`)
	postgresRx     = regexp.MustCompile(`django\.db\.backends\.postgresql|postgres(?:ql)?://|gorm\.io/driver/postgres`)
	mysqlRx        = regexp.MustCompile(`django\.db\.backends\.mysql|mysql://|gorm\.io/driver/mysql`)
	goMainRx       = regexp.MustCompile(`(?m)^package main\b`)
	goFuncMainRx   = regexp.MustCompile(`(?m)^func main\(\)`)
	springMainRx   = regexp.MustCompile(`@SpringBootApplication`)
	fastAPIRx      = regexp.MustCompile(`(?m)^(\w+)\s*=\s*FastAPI\(`)
	flaskRx        = regexp.MustCompile(`(?m)^(\w+)\s*=\s*Flask\(`)
	goVersionRx    = regexp.MustCompile(`(?m)^go\s+(\d+\.\d+(?:\.\d+)?)`)
	javaVersionRx  = regexp.MustCompile(`<java\.version>\s*([\d.]+)\s*</java\.version>`)
	pyRequiresRx   = regexp.MustCompile(`requires-python\s*=\s*["']([^"']+)["']`)
	gradleJavaRx   = regexp.MustCompile(`(?:sourceCompatibility|languageVersion)\s*[=(]\s*(?:JavaVersion\.VERSION_|JavaLanguageVersion\.of\()?['"]?(\d+)`)
	appManifestSet = map[string]bool{"package.json": true, "pyproject.toml": true, "requirements.txt": true, "Pipfile": true, "go.mod": true, "pom.xml": true, "build.gradle": true, "build.gradle.kts": true}
)

// analyseSource synthesises services for app roots when no container or
// orchestration definition exists. It is a no-op otherwise.
func (s *scanner) analyseSource() {
	for _, svc := range s.services {
		if svc.Kind == "app" {
			return
		}
	}
	roots := s.appRoots()
	for _, root := range roots {
		svc := s.analyseRoot(root)
		if svc != nil {
			s.services["source:"+svc.Name] = svc
		}
	}
}

// appRoots returns directories containing a dependency manifest, shallowest first,
// excluding roots nested inside another root and test/example directories.
func (s *scanner) appRoots() []string {
	set := map[string]bool{}
	for _, m := range s.files[kindManifest] {
		dir := filepath.Dir(m)
		rel := s.rel(dir)
		if isTestPath(rel) || strings.Contains(strings.ToLower(rel), "example") || strings.Contains(strings.ToLower(rel), "docs") {
			continue
		}
		if appManifestSet[filepath.Base(m)] {
			set[dir] = true
		}
	}
	var dirs []string
	for d := range set {
		dirs = append(dirs, d)
	}
	sort.Slice(dirs, func(i, j int) bool {
		di, dj := strings.Count(dirs[i], string(os.PathSeparator)), strings.Count(dirs[j], string(os.PathSeparator))
		if di != dj {
			return di < dj
		}
		return dirs[i] < dirs[j]
	})
	var roots []string
	for _, d := range dirs {
		nested := false
		for _, r := range roots {
			if strings.HasPrefix(d+string(os.PathSeparator), r+string(os.PathSeparator)) {
				nested = true
				break
			}
		}
		if !nested {
			roots = append(roots, d)
		}
	}
	return roots
}

type srcFile struct {
	rel  string
	lang string
	data []byte
}

func (s *scanner) analyseRoot(root string) *Service {
	info := &SourceInfo{}
	var manifests []string
	var deps strings.Builder
	for _, m := range s.files[kindManifest] {
		if filepath.Dir(m) == root {
			manifests = append(manifests, s.rel(m))
			if b, err := readLimited(m); err == nil {
				deps.Write(bytes.ToLower(b))
				deps.WriteByte('\n')
			}
		}
	}
	sort.Strings(manifests)
	info.Manifests = manifests
	info.Language = languageOf(manifests)
	if info.Language == "" {
		return nil
	}
	depText := deps.String()
	defaultPort := 0
	for _, r := range frameworkRules {
		if r.lang == info.Language && strings.Contains(depText, r.needle) {
			info.Framework, defaultPort = r.framework, r.defaultPort
			break
		}
	}

	files := s.sourceFilesUnder(root)
	info.RuntimeVersion = runtimeVersion(root, info.Language)
	info.Entry, info.StartCommand = s.entry(root, info, files)

	svc := &Service{Name: serviceNameFor(root, s.root, info.Framework), Kind: "app", Origin: "source", BuildCtx: s.rel(root), Source: info}
	if svc.BuildCtx == "" {
		svc.BuildCtx = "."
	}

	// Port: first explicit evidence in code or config, else the framework default.
	for _, f := range files {
		if p, line := findPort(f.data); p > 0 {
			svc.Ports = []int{p}
			info.PortEvidence = fmt.Sprintf("%s:%d", f.rel, line)
			break
		}
	}
	if len(svc.Ports) == 0 && defaultPort > 0 {
		svc.Ports = []int{defaultPort}
		info.PortEvidence = "framework default (" + info.Framework + ")"
	}

	// A manifest alone does not make a service: with no web framework, entry point, start
	// command or port this is a library (or tooling), and inventing a service around it would
	// deploy something nobody asked for (eval case library-only).
	if info.Framework == "" && info.Entry == "" && info.StartCommand == "" && len(svc.Ports) == 0 {
		s.warn("%s at %s looks like a library (no web framework, entry point, start command or port): not treated as a service",
			strings.Join(manifests, ", "), svc.BuildCtx)
		return nil
	}

	// Environment variable names read by the code (names only) and datastore hints.
	seen := map[string]bool{}
	for _, f := range files {
		for _, rx := range envReadRx[f.lang] {
			for _, loc := range rx.FindAllSubmatchIndex(f.data, -1) {
				name := string(f.data[loc[2]:loc[3]])
				if seen[name] || name == "NODE_ENV" {
					continue
				}
				seen[name] = true
				svc.EnvVarNames = append(svc.EnvVarNames, name)
				info.EnvEvidence = append(info.EnvEvidence, fmt.Sprintf("%s %s:%d", name, f.rel, lineOf(f.data, loc[0])))
				s.envNames[name] = true
			}
		}
		evidence := func(rx *regexp.Regexp) string {
			if loc := rx.FindIndex(f.data); loc != nil {
				return fmt.Sprintf("%s:%d", f.rel, lineOf(f.data, loc[0]))
			}
			return ""
		}
		if ev := evidence(sqliteRx); ev != "" {
			s.addStore(&Datastore{Engine: "sqlite", Category: "embedded", Evidence: ev})
		}
		if ev := evidence(postgresRx); ev != "" {
			s.addStore(&Datastore{Engine: "postgres", Category: "relational", Evidence: ev})
		}
		if ev := evidence(mysqlRx); ev != "" {
			s.addStore(&Datastore{Engine: "mysql", Category: "relational", Evidence: ev})
		}
	}
	if strings.Contains(depText, "gorm.io/driver/sqlite") || strings.Contains(depText, "better-sqlite3") {
		s.addStore(&Datastore{Engine: "sqlite", Category: "embedded", Evidence: manifests[0]})
	}
	svc.EnvVarNames = uniqSorted(svc.EnvVarNames)
	sort.Strings(info.EnvEvidence)
	return svc
}

func languageOf(manifests []string) string {
	for _, m := range manifests {
		switch filepath.Base(m) {
		case "go.mod":
			return "go"
		case "pom.xml", "build.gradle", "build.gradle.kts":
			return "java"
		case "pyproject.toml", "requirements.txt", "Pipfile":
			return "python"
		case "package.json":
			return "javascript"
		}
	}
	return ""
}

// sourceFilesUnder returns non-test source files under root, entry candidates first.
func (s *scanner) sourceFilesUnder(root string) []srcFile {
	var out []srcFile
	for _, p := range s.files[kindSource] {
		if !strings.HasPrefix(p, root+string(os.PathSeparator)) && filepath.Dir(p) != root {
			continue
		}
		rel := s.rel(p)
		if isTestPath(rel) || len(out) >= maxSourceFiles {
			continue
		}
		lang := sourceExts[strings.ToLower(filepath.Ext(p))]
		if lang == "" {
			lang = "config"
		}
		b, err := os.ReadFile(p) // #nosec G304 -- file found by WalkDir under the scanned repository
		if err != nil || len(b) > maxSourceBytes {
			continue
		}
		out = append(out, srcFile{rel: rel, lang: lang, data: b})
	}
	// Shallow files (likely entry points and settings) first, then path order.
	sort.SliceStable(out, func(i, j int) bool {
		di, dj := strings.Count(out[i].rel, "/"), strings.Count(out[j].rel, "/")
		if di != dj {
			return di < dj
		}
		return out[i].rel < out[j].rel
	})
	return out
}

func runtimeVersion(root, lang string) string {
	read := func(name string) string {
		b, err := readLimited(filepath.Join(root, name))
		if err != nil {
			return ""
		}
		return string(b)
	}
	switch lang {
	case "python":
		if v := strings.TrimSpace(read(".python-version")); v != "" {
			return v
		}
		if v := strings.TrimPrefix(strings.TrimSpace(read("runtime.txt")), "python-"); v != "" {
			return v
		}
		if m := pyRequiresRx.FindStringSubmatch(read("pyproject.toml")); m != nil {
			return m[1]
		}
	case "javascript":
		var pkg struct {
			Engines map[string]string `json:"engines"`
		}
		if json.Unmarshal([]byte(read("package.json")), &pkg) == nil && pkg.Engines["node"] != "" {
			return pkg.Engines["node"]
		}
		return strings.TrimSpace(read(".nvmrc"))
	case "go":
		if m := goVersionRx.FindStringSubmatch(read("go.mod")); m != nil {
			return m[1]
		}
	case "java":
		if m := javaVersionRx.FindStringSubmatch(read("pom.xml")); m != nil {
			return m[1]
		}
		for _, g := range []string{"build.gradle", "build.gradle.kts"} {
			if m := gradleJavaRx.FindStringSubmatch(read(g)); m != nil {
				return m[1]
			}
		}
	}
	return ""
}

// entry finds the entry point and any declared start command.
func (s *scanner) entry(root string, info *SourceInfo, files []srcFile) (string, string) {
	exists := func(rel string) bool {
		_, err := os.Stat(filepath.Join(root, rel))
		return err == nil
	}
	relTo := func(f srcFile) string {
		r, err := filepath.Rel(root, filepath.Join(s.root, f.rel))
		if err != nil {
			return f.rel
		}
		return filepath.ToSlash(r)
	}
	switch info.Language {
	case "javascript":
		var pkg struct {
			Main    string            `json:"main"`
			Scripts map[string]string `json:"scripts"`
		}
		if b, err := readLimited(filepath.Join(root, "package.json")); err == nil {
			_ = json.Unmarshal(b, &pkg)
		}
		entry := pkg.Main
		for _, c := range []string{"server.js", "app.js", "index.js", "src/main.ts", "src/index.ts", "src/server.ts", "main.js"} {
			if entry == "" && exists(c) {
				entry = c
			}
		}
		return entry, pkg.Scripts["start"]
	case "python":
		for _, f := range files {
			base := filepath.Base(f.rel)
			if info.Framework == "django" && base == "wsgi.py" {
				mod := strings.TrimSuffix(strings.ReplaceAll(relTo(f), "/", "."), ".py")
				return mod + ":application", ""
			}
			if info.Framework == "fastapi" {
				if m := fastAPIRx.FindSubmatch(f.data); m != nil {
					return strings.TrimSuffix(strings.ReplaceAll(relTo(f), "/", "."), ".py") + ":" + string(m[1]), ""
				}
			}
			if info.Framework == "flask" {
				if m := flaskRx.FindSubmatch(f.data); m != nil {
					return strings.TrimSuffix(strings.ReplaceAll(relTo(f), "/", "."), ".py") + ":" + string(m[1]), ""
				}
			}
		}
		for _, c := range []string{"manage.py", "main.py", "app.py", "wsgi.py"} {
			if exists(c) {
				return c, ""
			}
		}
	case "go":
		for _, f := range files {
			if f.lang == "go" && goMainRx.Match(f.data) && goFuncMainRx.Match(f.data) {
				dir := filepath.ToSlash(filepath.Dir(relTo(f)))
				if dir == "." {
					return ".", ""
				}
				return "./" + dir, ""
			}
		}
	case "java":
		for _, f := range files {
			if f.lang == "java" && springMainRx.Match(f.data) {
				return relTo(f), ""
			}
		}
	}
	return "", ""
}

func findPort(b []byte) (int, int) {
	sc := bufio.NewScanner(bytes.NewReader(b))
	sc.Buffer(make([]byte, 0, 64<<10), 1<<20)
	line := 0
	for sc.Scan() {
		line++
		t := sc.Text()
		if strings.HasPrefix(strings.TrimSpace(t), "//") || strings.HasPrefix(strings.TrimSpace(t), "#") {
			continue
		}
		for _, rx := range portRx {
			if m := rx.FindStringSubmatch(t); m != nil {
				if p, err := strconv.Atoi(m[1]); err == nil && p >= 80 && p <= 65535 {
					return p, line
				}
			}
		}
	}
	return 0, 0
}

func lineOf(b []byte, off int) int { return bytes.Count(b[:off], []byte{'\n'}) + 1 }

var nonDNS = regexp.MustCompile(`[^a-z0-9-]+`)

// serviceNameFor derives a short, DNS-safe service name. A service at the repository root
// is named "web" (web framework detected) or "app", because the application name already
// carries the repository name and cloud resource names combine both (IAM roles: 64 chars).
// Nested app roots (monorepos) use their directory name, capped at 20 characters.
func serviceNameFor(root, repoRoot, framework string) string {
	if root == repoRoot {
		if framework != "" {
			return "web"
		}
		return "app"
	}
	n := strings.ToLower(filepath.Base(root))
	n = strings.Trim(nonDNS.ReplaceAllString(n, "-"), "-")
	if len(n) > 20 {
		n = strings.Trim(n[:20], "-")
	}
	if n == "" || n[0] < 'a' || n[0] > 'z' {
		n = "app-" + n
	}
	return n
}
