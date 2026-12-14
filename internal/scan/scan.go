package scan

import (
	"bufio"
	"bytes"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strconv"
	"strings"

	"gopkg.in/yaml.v3"
)

// skipDirs are never descended into.
var skipDirs = map[string]bool{
	".git": true, "node_modules": true, "vendor": true, "dist": true, "build": true,
	"target": true, ".terraform": true, ".next": true, ".turbo": true, "__pycache__": true,
	".venv": true, "venv": true, ".infra-pilot": true,
}

// maxFileSize bounds how much of any single file is parsed.
const maxFileSize = 2 << 20 // 2 MiB

var manifestLang = map[string]string{
	"package.json": "javascript", "pom.xml": "java", "build.gradle": "java", "build.gradle.kts": "kotlin",
	"go.mod": "go", "requirements.txt": "python", "pyproject.toml": "python", "Pipfile": "python",
	"Cargo.toml": "rust", "Gemfile": "ruby", "composer.json": "php",
}

// Scan analyses the repository at root.
func Scan(root string) (*Profile, error) {
	abs, err := filepath.Abs(root)
	if err != nil {
		return nil, err
	}
	if st, err := os.Stat(abs); err != nil || !st.IsDir() {
		return nil, fmt.Errorf("repository path %q is not a directory", root)
	}
	s := &scanner{root: abs, services: map[string]*Service{}, stores: map[string]*Datastore{},
		langs: map[string]bool{}, envNames: map[string]bool{}, files: map[fileKind][]string{}}
	if err := filepath.WalkDir(abs, s.visit); err != nil {
		return nil, err
	}
	// Process in a fixed order so results do not depend on directory layout:
	// orchestration files define services; Dockerfiles and manifests enrich them.
	for _, k := range []fileKind{kindCompose, kindKubernetes, kindServerless, kindDockerfile, kindManifest, kindEnvExample} {
		sort.Strings(s.files[k])
		if k == kindCompose {
			sortCompose(s.root, s.files[k])
		}
		for _, path := range s.files[k] {
			s.process(k, path)
		}
	}
	sort.Strings(s.files[kindSource])
	s.analyseSource() // source-only repositories: derive services from code
	sort.Strings(s.platform)
	p := s.profile()
	p.CurrentPlatform = s.detectPlatform(p)
	return p, nil
}

type fileKind int

const (
	kindCompose fileKind = iota
	kindKubernetes
	kindServerless
	kindDockerfile
	kindManifest
	kindEnvExample
	kindSource // code/config read only by source analysis
)

func (s *scanner) process(k fileKind, path string) {
	switch k {
	case kindCompose:
		s.src.Compose = append(s.src.Compose, s.rel(path))
		s.readCompose(path)
	case kindKubernetes:
		s.readKubernetes(path)
	case kindServerless:
		s.src.Serverless = append(s.src.Serverless, s.rel(path))
		s.readServerless(path)
	case kindDockerfile:
		s.src.Dockerfiles = append(s.src.Dockerfiles, s.rel(path))
		s.readDockerfile(path)
	case kindManifest:
		s.langs[manifestLang[filepath.Base(path)]] = true
		s.src.Manifests = append(s.src.Manifests, s.rel(path))
		s.readDependencies(path)
	case kindEnvExample:
		s.src.EnvExamples = append(s.src.EnvExamples, s.rel(path))
		s.readEnvNames(path)
	}
}

type scanner struct {
	root      string
	services  map[string]*Service
	stores    map[string]*Datastore
	functions []Function
	langs     map[string]bool
	envNames  map[string]bool
	src       Sources
	warnings  []string
	files     map[fileKind][]string
	platform  []string // files that may show where the app runs today (platform.go)
}

func (s *scanner) rel(p string) string {
	r, err := filepath.Rel(s.root, p)
	if err != nil {
		return p
	}
	return filepath.ToSlash(r)
}

func (s *scanner) warn(format string, a ...any) {
	s.warnings = append(s.warnings, fmt.Sprintf(format, a...))
}

func (s *scanner) visit(path string, d fs.DirEntry, err error) error {
	if err != nil {
		if errors.Is(err, fs.ErrPermission) {
			return nil
		}
		return err
	}
	name := d.Name()
	if d.IsDir() {
		if path != s.root && (skipDirs[name] || strings.HasPrefix(name, ".")) && name != ".github" {
			return filepath.SkipDir
		}
		return nil
	}
	if !d.Type().IsRegular() {
		return nil
	}
	lower := strings.ToLower(name)
	add := func(k fileKind) { s.files[k] = append(s.files[k], path) }
	switch {
	case isSecretEnvFile(name):
		return nil // never read secret values
	case isEnvExample(lower):
		add(kindEnvExample)
	case lower == "dockerfile" || strings.HasPrefix(lower, "dockerfile.") || strings.HasSuffix(lower, ".dockerfile"):
		add(kindDockerfile)
	case isComposeFile(lower):
		add(kindCompose)
	case lower == "serverless.yml" || lower == "serverless.yaml":
		add(kindServerless)
	case strings.HasSuffix(lower, ".yaml") || strings.HasSuffix(lower, ".yml"):
		add(kindKubernetes)
	}
	s.platformFile(s.rel(path), lower)
	if _, ok := manifestLang[name]; ok {
		add(kindManifest)
	}
	if isSourceFile(name) && len(s.files[kindSource]) < maxSourceFiles {
		add(kindSource)
	}
	return nil
}

func isSecretEnvFile(name string) bool {
	l := strings.ToLower(name)
	return l == ".env" || (strings.HasPrefix(l, ".env.") && !isEnvExample(l))
}

func isEnvExample(l string) bool {
	return l == ".env.example" || l == ".env.sample" || l == ".env.template" || l == "env.example"
}

func isComposeFile(l string) bool {
	return (strings.HasPrefix(l, "docker-compose") || strings.HasPrefix(l, "compose")) &&
		(strings.HasSuffix(l, ".yml") || strings.HasSuffix(l, ".yaml"))
}

func readLimited(path string) ([]byte, error) {
	f, err := os.Open(path) // #nosec G304 -- regular file found by WalkDir under the scanned repository (symlinks skipped); read with a size limit
	if err != nil {
		return nil, err
	}
	defer f.Close()
	return io.ReadAll(io.LimitReader(f, maxFileSize))
}

var envKeyRx = regexp.MustCompile(`^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=`)

func (s *scanner) readEnvNames(path string) {
	b, err := readLimited(path)
	if err != nil {
		s.warn("cannot read %s: %v", s.rel(path), err)
		return
	}
	sc := bufio.NewScanner(bytes.NewReader(b))
	for sc.Scan() {
		if m := envKeyRx.FindStringSubmatch(sc.Text()); m != nil {
			s.envNames[m[1]] = true // name only; value discarded
		}
	}
}

var exposeRx = regexp.MustCompile(`(?i)^\s*EXPOSE\s+(.+)$`)

func (s *scanner) readDockerfile(path string) {
	b, err := readLimited(path)
	if err != nil {
		return
	}
	var ports []int
	var copySrcs []string
	sc := bufio.NewScanner(bytes.NewReader(b))
	for sc.Scan() {
		copySrcs = append(copySrcs, copySources(sc.Text())...)
		if m := exposeRx.FindStringSubmatch(sc.Text()); m != nil {
			for _, f := range strings.Fields(m[1]) {
				if p, err := strconv.Atoi(strings.Split(f, "/")[0]); err == nil {
					ports = append(ports, p)
				}
			}
		}
	}
	dir := filepath.Dir(path)
	rel := s.rel(path)
	name := dockerfileServiceName(s.root, path)
	ctxDir, missing := inferContext(s.root, dir, copySrcs)
	// Attach to an existing service, in order of evidence strength:
	// 1) explicitly referenced Dockerfile, 2) same build context, 3) same name.
	for _, match := range []func(*Service) bool{
		func(svc *Service) bool { return svc.Dockerfile == rel },
		func(svc *Service) bool {
			return svc.Dockerfile == "" && svc.BuildCtx != "" && filepath.Clean(filepath.Join(s.root, svc.BuildCtx)) == dir
		},
		func(svc *Service) bool { return svc.Dockerfile == "" && svc.Kind == "app" && svc.Name == name },
	} {
		for _, k := range sortedKeys(s.services) {
			if svc := s.services[k]; match(svc) {
				svc.Ports = mergeInts(svc.Ports, ports)
				svc.Dockerfile = rel
				if svc.BuildCtx == "" {
					svc.BuildCtx = s.rel(ctxDir)
					svc.MissingBuildInputs = missing
				} else {
					_, svc.MissingBuildInputs = inferContext(s.root, filepath.Join(s.root, svc.BuildCtx), copySrcs)
				}
				return
			}
		}
	}
	key := "dockerfile:" + rel
	s.services[key] = &Service{Name: name, Kind: "app", Origin: "dockerfile", Dockerfile: rel,
		BuildCtx: s.rel(ctxDir), Ports: ports, MissingBuildInputs: missing}
}

var copyRx = regexp.MustCompile(`(?i)^\s*(COPY|ADD)\s+(.+)$`)

// copySources returns local source paths of a COPY/ADD instruction (not --from stages or URLs).
func copySources(line string) []string {
	m := copyRx.FindStringSubmatch(line)
	if m == nil || strings.Contains(strings.ToLower(m[2]), "--from") {
		return nil
	}
	var args []string
	for _, f := range strings.Fields(m[2]) {
		if !strings.HasPrefix(f, "--") {
			args = append(args, strings.Trim(f, `"[],`))
		}
	}
	if len(args) < 2 {
		return nil
	}
	var out []string
	for _, a := range args[:len(args)-1] {
		if a != "" && !strings.Contains(a, "://") && !strings.Contains(a, "$") {
			out = append(out, a)
		}
	}
	return out
}

// inferContext picks the build context (the Dockerfile's directory or the repository root)
// in which the most COPY/ADD sources exist, and lists the sources missing from it.
func inferContext(root, dir string, srcs []string) (string, []string) {
	best, bestMissing := dir, []string(nil)
	bestFound := -1
	for _, cand := range []string{dir, root} {
		found, missing := 0, []string{}
		for _, src := range srcs {
			if matches, _ := filepath.Glob(filepath.Join(cand, src)); len(matches) > 0 {
				found++
			} else {
				missing = append(missing, src)
			}
		}
		if found > bestFound {
			best, bestMissing, bestFound = cand, missing, found
		}
	}
	if len(bestMissing) == 0 {
		bestMissing = nil
	}
	return best, bestMissing
}

// genericDirs are directory names that do not identify a service.
var genericDirs = map[string]bool{"src": true, "app": true, "docker": true, "build": true, "deploy": true, "server": true}

// dockerfileServiceName derives a service name: "Dockerfile.<name>" wins,
// otherwise the nearest non-generic directory name.
func dockerfileServiceName(root, path string) string {
	base := filepath.Base(path)
	if l := strings.ToLower(base); strings.HasPrefix(l, "dockerfile.") {
		return base[len("dockerfile."):]
	} else if strings.HasSuffix(l, ".dockerfile") {
		return base[:len(base)-len(".dockerfile")]
	}
	dir := filepath.Dir(path)
	for dir != root && genericDirs[strings.ToLower(filepath.Base(dir))] {
		dir = filepath.Dir(dir)
	}
	return filepath.Base(dir)
}

func sortedKeys(m map[string]*Service) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}

// ---- docker compose ----

type composeFile struct {
	Services map[string]composeService `yaml:"services"`
}

type composeService struct {
	Image       string    `yaml:"image"`
	Build       yaml.Node `yaml:"build"`
	Ports       []any     `yaml:"ports"`
	Expose      []any     `yaml:"expose"`
	Environment yaml.Node `yaml:"environment"`
	DependsOn   yaml.Node `yaml:"depends_on"`
	Volumes     []any     `yaml:"volumes"`
	Deploy      struct {
		Replicas int `yaml:"replicas"`
	} `yaml:"deploy"`
}

func (s *scanner) readCompose(path string) {
	b, err := readLimited(path)
	if err != nil {
		return
	}
	var cf composeFile
	if err := yaml.Unmarshal(b, &cf); err != nil {
		s.warn("cannot parse compose file %s: %v", s.rel(path), err)
		return
	}
	base := filepath.Dir(path)
	for name, cs := range cf.Services {
		svc := &Service{Name: name, Origin: "compose", Image: cs.Image, Replicas: cs.Deploy.Replicas}
		ctx, df := composeBuild(cs.Build)
		if ctx != "" {
			svc.BuildCtx = s.rel(filepath.Join(base, ctx))
			if df != "" {
				svc.Dockerfile = s.rel(filepath.Join(base, ctx, df))
			}
		}
		for _, p := range append(cs.Ports, cs.Expose...) {
			if n := containerPort(fmt.Sprint(p)); n > 0 {
				svc.Ports = mergeInts(svc.Ports, []int{n})
			}
		}
		svc.EnvVarNames = nodeKeys(cs.Environment)
		svc.Env = nodeEnvValues(cs.Environment)
		svc.DependsOn = nodeKeys(cs.DependsOn)
		svc.Files = s.composeFiles(base, cs.Volumes)
		kind, ds := classifyImage(cs.Image)
		svc.Kind = kind
		if ds != nil {
			ds.Evidence = s.rel(path) + "#" + name
			s.addStore(ds)
		}
		for _, n := range svc.EnvVarNames {
			s.envNames[n] = true
		}
		if prev, ok := s.services["compose:"+name]; ok {
			svc = mergeCompose(prev, svc)
		}
		s.services["compose:"+name] = svc
	}
}

// mergeCompose combines two compose definitions of one service (for example docker-compose.yml and
// a test or override file): the earlier, primary definition wins on scalars and the lists are united.
// Overwriting lost the env of worker/result in example-voting-app (2026-12-03).
func mergeCompose(prev, next *Service) *Service {
	m := *prev
	if m.Image == "" && m.BuildCtx == "" { // a service built from source never switches to a prebuilt image
		m.Image, m.BuildCtx, m.Dockerfile = next.Image, next.BuildCtx, next.Dockerfile
	}
	if m.Replicas == 0 {
		m.Replicas = next.Replicas
	}
	m.Ports = mergeInts(m.Ports, next.Ports)
	m.EnvVarNames = uniqSorted(append(append([]string{}, m.EnvVarNames...), next.EnvVarNames...))
	m.DependsOn = uniqSorted(append(append([]string{}, m.DependsOn...), next.DependsOn...))
	have := map[string]bool{}
	for _, e := range m.Env {
		have[e.Name] = true
	}
	for _, e := range next.Env {
		if !have[e.Name] {
			m.Env = append(m.Env, e)
		}
	}
	seen := map[string]bool{}
	for _, f := range m.Files {
		seen[f.Path] = true
	}
	for _, f := range next.Files {
		if !seen[f.Path] {
			m.Files = append(m.Files, f)
		}
	}
	return &m
}

func composeBuild(n yaml.Node) (ctx, dockerfile string) {
	switch n.Kind {
	case yaml.ScalarNode:
		return n.Value, ""
	case yaml.MappingNode:
		for i := 0; i+1 < len(n.Content); i += 2 {
			switch n.Content[i].Value {
			case "context":
				ctx = n.Content[i+1].Value
			case "dockerfile":
				dockerfile = n.Content[i+1].Value
			}
		}
	}
	return
}

// containerPort extracts the container-side port from compose port syntax
// ("8080", "80:8080", "127.0.0.1:80:8080/tcp", "${PORT:-80}:8080").
func containerPort(spec string) int {
	spec = strings.Split(spec, "/")[0]
	parts := strings.Split(spec, ":")
	last := parts[len(parts)-1]
	last = strings.Trim(last, "}\"' ")
	if i := strings.Index(last, "-"); i > 0 { // ranges: take the first
		last = last[:i]
	}
	n, err := strconv.Atoi(last)
	if err != nil {
		return 0
	}
	return n
}

var (
	secretEnvName = regexp.MustCompile(`(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential|access[_-]?key|auth|session|cookie|salt|signing|dsn|(^|_)(key|pass|pwd)$)`)
	credentialURL = regexp.MustCompile(`://[^/@\s:]+:[^/@\s]*@`)
)

const maxEnvValueLen = 200

// keepEnv filters to literal, non-secret values, sorted by name.
func keepEnv(in []EnvValue) []EnvValue {
	seen := map[string]bool{}
	var out []EnvValue
	for _, e := range in {
		v := strings.TrimSpace(e.Value)
		if e.Name == "" || v == "" || seen[e.Name] ||
			strings.Contains(v, "${") || strings.Contains(v, "$(") ||
			secretEnvName.MatchString(e.Name) || credentialURL.MatchString(v) {
			continue
		}
		if len(v) > maxEnvValueLen {
			v = v[:maxEnvValueLen]
		}
		seen[e.Name] = true
		out = append(out, EnvValue{Name: e.Name, Value: v})
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out
}

// nodeEnvValues extracts literal values from a compose environment list ("A=1") or mapping ({A: 1}).
func nodeEnvValues(n yaml.Node) []EnvValue {
	var vals []EnvValue
	switch n.Kind {
	case yaml.SequenceNode:
		for _, c := range n.Content {
			if k, v, ok := strings.Cut(c.Value, "="); ok {
				vals = append(vals, EnvValue{Name: strings.TrimSpace(k), Value: v})
			}
		}
	case yaml.MappingNode:
		for i := 0; i+1 < len(n.Content); i += 2 {
			if v := n.Content[i+1]; v.Kind == yaml.ScalarNode && v.Tag != "!!null" {
				vals = append(vals, EnvValue{Name: n.Content[i].Value, Value: v.Value})
			}
		}
	}
	return keepEnv(vals)
}

// nodeKeys returns names from a YAML list ("A=1", "A") or mapping ({A: 1}).
func nodeKeys(n yaml.Node) []string {
	var out []string
	switch n.Kind {
	case yaml.SequenceNode:
		for _, c := range n.Content {
			out = append(out, strings.SplitN(c.Value, "=", 2)[0])
		}
	case yaml.MappingNode:
		for i := 0; i < len(n.Content); i += 2 {
			out = append(out, n.Content[i].Value)
		}
	}
	return uniqSorted(out)
}

// ---- kubernetes ----

type k8sDoc struct {
	Kind     string `yaml:"kind"`
	Metadata struct {
		Name string `yaml:"name"`
	} `yaml:"metadata"`
	Spec struct {
		Replicas int `yaml:"replicas"`
		Template struct {
			Spec k8sPodSpec `yaml:"spec"`
		} `yaml:"template"`
	} `yaml:"spec"`
}

type k8sPodSpec struct {
	Containers []struct {
		Name  string `yaml:"name"`
		Image string `yaml:"image"`
		Ports []struct {
			ContainerPort int `yaml:"containerPort"`
		} `yaml:"ports"`
		Env []struct {
			Name      string `yaml:"name"`
			Value     string `yaml:"value"`
			ValueFrom any    `yaml:"valueFrom"`
		} `yaml:"env"`
		ReadinessProbe k8sProbe `yaml:"readinessProbe"`
		LivenessProbe  k8sProbe `yaml:"livenessProbe"`
	} `yaml:"containers"`
}

type k8sProbe struct {
	HTTPGet struct {
		Path string `yaml:"path"`
	} `yaml:"httpGet"`
}

var workloadKinds = map[string]bool{"Deployment": true, "StatefulSet": true, "DaemonSet": true}

func (s *scanner) readKubernetes(path string) {
	if strings.EqualFold(filepath.Base(path), "Chart.yaml") {
		s.src.Helm = append(s.src.Helm, s.rel(filepath.Dir(path)))
		return
	}
	b, err := readLimited(path)
	if err != nil || !bytes.Contains(b, []byte("kind:")) || !bytes.Contains(b, []byte("apiVersion:")) {
		return
	}
	if bytes.Contains(b, []byte("{{")) {
		return // templated (Helm/Go template): not plain YAML; the chart is recorded via Chart.yaml
	}
	dec := yaml.NewDecoder(bytes.NewReader(b))
	found := false
	for {
		var doc k8sDoc
		if err := dec.Decode(&doc); err != nil {
			if !errors.Is(err, io.EOF) {
				s.warn("cannot parse YAML %s: %v", s.rel(path), err)
			}
			break
		}
		if !workloadKinds[doc.Kind] {
			continue
		}
		found = true
		for _, c := range doc.Spec.Template.Spec.Containers {
			name := doc.Metadata.Name
			if len(doc.Spec.Template.Spec.Containers) > 1 {
				name = doc.Metadata.Name + "/" + c.Name
			}
			svc := &Service{Name: name, Origin: "kubernetes", Image: c.Image, Replicas: doc.Spec.Replicas,
				HealthPath: firstNonEmpty(c.ReadinessProbe.HTTPGet.Path, c.LivenessProbe.HTTPGet.Path)}
			for _, p := range c.Ports {
				svc.Ports = mergeInts(svc.Ports, []int{p.ContainerPort})
			}
			var vals []EnvValue
			for _, e := range c.Env {
				svc.EnvVarNames = append(svc.EnvVarNames, e.Name)
				s.envNames[e.Name] = true
				if e.ValueFrom == nil {
					vals = append(vals, EnvValue{Name: e.Name, Value: e.Value})
				}
			}
			svc.EnvVarNames = uniqSorted(svc.EnvVarNames)
			svc.Env = keepEnv(vals)
			kind, ds := classifyImage(c.Image)
			svc.Kind = kind
			if ds != nil {
				ds.Evidence = s.rel(path) + "#" + name
				s.addStore(ds)
			}
			key := "kubernetes:" + name
			if _, exists := s.services["compose:"+name]; exists {
				continue // compose definition wins; avoid duplicates
			}
			s.services[key] = svc
		}
	}
	if found {
		s.src.Kubernetes = append(s.src.Kubernetes, s.rel(path))
	}
}

// ---- serverless framework ----

type serverlessFile struct {
	Provider struct {
		Runtime string `yaml:"runtime"`
	} `yaml:"provider"`
	Functions map[string]struct {
		Handler string           `yaml:"handler"`
		Runtime string           `yaml:"runtime"`
		Events  []map[string]any `yaml:"events"`
	} `yaml:"functions"`
	Resources struct {
		Resources map[string]struct {
			Type string `yaml:"Type"`
		} `yaml:"Resources"`
	} `yaml:"resources"`
}

func (s *scanner) readServerless(path string) {
	b, err := readLimited(path)
	if err != nil {
		return
	}
	var sf serverlessFile
	if err := yaml.Unmarshal(b, &sf); err != nil {
		s.warn("cannot parse %s: %v", s.rel(path), err)
		return
	}
	for name, f := range sf.Functions {
		rt := f.Runtime
		if rt == "" {
			rt = sf.Provider.Runtime
		}
		trig := ""
		for _, e := range f.Events {
			for k := range e {
				trig = k
			}
		}
		s.functions = append(s.functions, Function{Name: name, Runtime: rt, Handler: f.Handler, Trigger: trig, Origin: "serverless"})
		if strings.HasPrefix(rt, "python") {
			s.langs["python"] = true
		} else if strings.HasPrefix(rt, "nodejs") {
			s.langs["javascript"] = true
		}
	}
	for logical, r := range sf.Resources.Resources {
		if r.Type == "AWS::DynamoDB::Table" {
			s.addStore(&Datastore{Engine: "dynamodb", Category: "key-value", Evidence: s.rel(path) + "#" + logical})
		}
	}
}

// ---- language dependencies ----

func (s *scanner) readDependencies(path string) {
	b, err := readLimited(path)
	if err != nil {
		return
	}
	text := strings.ToLower(string(b))
	for _, r := range dependencyRules {
		if strings.Contains(text, r.needle) {
			s.addStore(&Datastore{Engine: r.engine, Category: r.category, Evidence: s.rel(path)})
		}
	}
}

// addStore records a datastore, keeping the first (most specific) evidence and any known version.
func (s *scanner) addStore(ds *Datastore) {
	if ex, ok := s.stores[ds.Engine]; ok {
		if ex.Version == "" && ds.Version != "" {
			ex.Version = ds.Version
		}
		return
	}
	s.stores[ds.Engine] = ds
}

func (s *scanner) profile() *Profile {
	p := &Profile{SchemaVersion: SchemaVersion, Repo: filepath.Base(s.root), Sources: s.src, Warnings: s.warnings}
	keys := make([]string, 0, len(s.services))
	for k := range s.services {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		svc := s.services[k]
		sort.Ints(svc.Ports)
		sort.Strings(svc.DependsOn)
		p.Services = append(p.Services, *svc)
	}
	for _, ds := range s.stores {
		p.Datastores = append(p.Datastores, *ds)
	}
	sort.Slice(p.Datastores, func(i, j int) bool { return p.Datastores[i].Engine < p.Datastores[j].Engine })
	sort.Slice(s.functions, func(i, j int) bool { return s.functions[i].Name < s.functions[j].Name })
	p.Functions = s.functions
	for l := range s.langs {
		p.Languages = append(p.Languages, l)
	}
	sort.Strings(p.Languages)
	for n := range s.envNames {
		p.EnvVarNames = append(p.EnvVarNames, n)
	}
	sort.Strings(p.EnvVarNames)
	for _, l := range [][]string{p.Sources.Helm, p.Sources.Compose, p.Sources.Kubernetes, p.Sources.Dockerfiles, p.Sources.Serverless, p.Sources.Manifests, p.Sources.EnvExamples} {
		sort.Strings(l)
	}
	if p.Services == nil {
		p.Services = []Service{}
	}
	if p.Datastores == nil {
		p.Datastores = []Datastore{}
	}
	if p.Languages == nil {
		p.Languages = []string{}
	}
	if p.EnvVarNames == nil {
		p.EnvVarNames = []string{}
	}
	return p
}

func firstNonEmpty(v ...string) string {
	for _, s := range v {
		if s != "" {
			return s
		}
	}
	return ""
}

func mergeInts(a, b []int) []int {
	seen := map[int]bool{}
	var out []int
	for _, x := range append(a, b...) {
		if x > 0 && !seen[x] {
			seen[x] = true
			out = append(out, x)
		}
	}
	sort.Ints(out)
	return out
}

func uniqSorted(in []string) []string {
	seen := map[string]bool{}
	var out []string
	for _, s := range in {
		s = strings.TrimSpace(s)
		if s != "" && !seen[s] {
			seen[s] = true
			out = append(out, s)
		}
	}
	sort.Strings(out)
	return out
}

// composeFiles returns the repository files a compose service bind-mounts (short "src:dst[:mode]"
// or long {type: bind, source, target} syntax). Directories and named volumes are skipped.
func (s *scanner) composeFiles(base string, vols []any) []FileMount {
	var out []FileMount
	for _, v := range vols {
		var src, dst string
		switch x := v.(type) {
		case string:
			parts := strings.Split(x, ":")
			if len(parts) < 2 {
				continue
			}
			src, dst = parts[0], parts[1]
		case map[string]any:
			if fmt.Sprint(x["type"]) != "bind" {
				continue
			}
			src, dst = fmt.Sprint(x["source"]), fmt.Sprint(x["target"])
		default:
			continue
		}
		if !strings.HasPrefix(src, ".") || !strings.HasPrefix(dst, "/") {
			continue // named volume or host path outside the repository
		}
		abs := filepath.Join(base, src)
		if fi, err := os.Stat(abs); err != nil || fi.IsDir() || !strings.HasPrefix(abs, s.root) {
			continue
		}
		out = append(out, FileMount{Path: dst, Source: s.rel(abs)})
	}
	return out
}

// sortCompose puts primary compose files first (docker-compose.yml / compose.yaml, shallowest first),
// then overrides, test and image variants, so the primary definition wins when they are merged.
func sortCompose(root string, files []string) {
	rank := func(p string) int {
		r := strings.Count(strings.TrimPrefix(p, root), string(filepath.Separator)) * 10
		switch filepath.Base(p) {
		case "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml":
		default:
			r += 5
		}
		return r
	}
	sort.SliceStable(files, func(i, j int) bool { return rank(files[i]) < rank(files[j]) })
}
