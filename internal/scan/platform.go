package scan

import (
	"os"
	"path"
	"path/filepath"
	"regexp"
	"slices"
	"sort"
	"strings"
)

// Platform kinds: where an application runs today, detected from files in its repository.
// The first group are hosting platforms (one of them becomes CurrentPlatform.Kind); the last
// group are managed services the application uses besides its host.
const (
	PlatformComposeServer = "compose-server"       // docker compose on a single server (e.g. EC2 behind Caddy)
	PlatformKubernetes    = "kubernetes"           // Kubernetes manifests or Helm charts
	PlatformServerless    = "serverless-framework" // serverless.yml
	PlatformSAM           = "aws-sam"              // SAM template.yaml (AWS::Serverless)
	PlatformVercel        = "vercel"               // vercel.json
	PlatformNetlify       = "netlify"              // netlify.toml
	PlatformFly           = "fly"                  // fly.toml
	PlatformAppEngine     = "app-engine"           // app.yaml with a runtime
	PlatformHeroku        = "heroku"               // Procfile
	PlatformStatic        = "static"               // index.html and no server code
	PlatformContainer     = "container"            // only Dockerfiles, no orchestration

	PlatformSupabase   = "supabase"    // supabase/ project (managed Postgres, auth, storage)
	PlatformTriggerDev = "trigger-dev" // trigger.config.* (managed background jobs)
)

// hostingOrder ranks hosting platforms: the most specific deployment evidence wins. A server
// compose file with deploy scripts says more about production than a Dockerfile does.
var hostingOrder = []string{
	PlatformComposeServer, PlatformKubernetes, PlatformServerless, PlatformSAM, PlatformVercel,
	PlatformNetlify, PlatformFly, PlatformAppEngine, PlatformHeroku, PlatformStatic, PlatformContainer,
}

// CurrentPlatform is where the application runs today. It holds only a kind and repository file
// paths: file contents are read to decide, but never copied into the profile, so repository text
// cannot reach the AI as instructions through this field.
type CurrentPlatform struct {
	Kind     string   `json:"kind"`              // a Platform* hosting kind
	Evidence []string `json:"evidence"`          // repo-relative paths that show it
	Also     []Signal `json:"also,omitempty"`    // other platforms and managed services found
	Compose  []string `json:"compose,omitempty"` // compose-server: compose files the server runs, in -f order
}

// Signal is one detected platform or managed service with its evidence files.
type Signal struct {
	Kind     string   `json:"kind"`
	Evidence []string `json:"evidence"`
}

// maxPlatformDepth bounds how deep platform files are looked for (apps/web/vercel.json is depth 3):
// examples and fixtures deeper in a repository say nothing about where it runs.
const maxPlatformDepth = 3

// platformFile records files that may show the current platform (called from visit).
func (s *scanner) platformFile(rel, lower string) {
	depth := strings.Count(rel, "/") + 1
	dirs := strings.Split(strings.ToLower(path.Dir(rel)), "/")
	inDeploy := slices.ContainsFunc(dirs, func(d string) bool { return strings.Contains(d, "deploy") })
	switch {
	case depth <= maxPlatformDepth && slices.Contains([]string{"vercel.json", "netlify.toml", "fly.toml", "procfile", "samconfig.toml"}, lower),
		depth <= maxPlatformDepth && (strings.HasPrefix(lower, "trigger.config.") || lower == "app.yaml" || lower == "app.yml" || lower == "template.yaml" || lower == "template.yml"),
		strings.HasPrefix(lower, "caddyfile"),
		slices.Contains(dirs, "supabase") && (lower == "config.toml" || slices.Contains(dirs, "migrations")),
		inDeploy && (strings.HasSuffix(lower, ".sh") || strings.HasSuffix(lower, ".service") || strings.HasSuffix(lower, ".timer")),
		depth <= 2 && strings.HasSuffix(lower, ".sh") && strings.Contains(lower, "deploy"),
		depth <= 2 && strings.HasSuffix(lower, ".md"):
		s.platform = append(s.platform, rel)
	}
}

var (
	composeCmdRx  = regexp.MustCompile(`(?i)docker[ -]compose`)
	ec2Rx         = regexp.MustCompile(`(?i)\b(ec2|lightsail|droplet|vps|single (server|host|instance))\b`)
	appEngineRx   = regexp.MustCompile(`(?m)^runtime:\s*\S`)
	samRx         = regexp.MustCompile(`AWS::Serverless`)
	prodComposeRx = regexp.MustCompile(`(?i)(^|[.-])(server|prod|production|live)([.-]|$)`)
)

// detectPlatform decides where the application runs today from the files recorded by visit and
// the services found. It is deterministic: same repository, same answer.
func (s *scanner) detectPlatform(p *Profile) *CurrentPlatform {
	found := map[string][]string{}
	add := func(kind string, paths ...string) { found[kind] = append(found[kind], paths...) }
	read := func(rel string) []byte {
		b, _ := readLimited(filepath.Join(s.root, filepath.FromSlash(rel)))
		return b
	}

	var hostEvidence []string // Caddyfiles, deploy scripts and docs that run compose on a server
	for _, rel := range s.platform {
		base := strings.ToLower(path.Base(rel))
		switch {
		case base == "vercel.json":
			add(PlatformVercel, rel)
		case base == "netlify.toml":
			add(PlatformNetlify, rel)
		case base == "fly.toml":
			add(PlatformFly, rel)
		case base == "procfile":
			add(PlatformHeroku, rel)
		case strings.HasPrefix(base, "trigger.config."):
			add(PlatformTriggerDev, rel)
		case base == "samconfig.toml":
			add(PlatformSAM, rel)
		case base == "app.yaml" || base == "app.yml":
			if appEngineRx.Match(read(rel)) {
				add(PlatformAppEngine, rel)
			}
		case base == "template.yaml" || base == "template.yml":
			if samRx.Match(read(rel)) {
				add(PlatformSAM, rel)
			}
		case strings.HasPrefix(base, "caddyfile"):
			hostEvidence = append(hostEvidence, rel)
		case strings.Contains(rel, "supabase/"):
			if len(found[PlatformSupabase]) == 0 { // one path is enough evidence
				add(PlatformSupabase, path.Join(rel[:strings.Index(rel, "supabase/")], "supabase"))
			}
		case strings.HasSuffix(base, ".md"):
			if b := read(rel); composeCmdRx.Match(b) && ec2Rx.Match(b) {
				hostEvidence = append(hostEvidence, rel)
			}
		default: // deploy scripts and systemd units
			if composeCmdRx.Match(read(rel)) {
				hostEvidence = append(hostEvidence, rel)
			}
		}
	}

	// compose-server: a production compose file plus evidence that a server runs it.
	var prod []string
	for _, c := range s.src.Compose {
		name := strings.TrimSuffix(strings.TrimSuffix(strings.ToLower(path.Base(c)), ".yml"), ".yaml")
		name = strings.TrimPrefix(strings.TrimPrefix(name, "docker-"), "compose")
		if prodComposeRx.MatchString(name) || strings.Contains(strings.ToLower(path.Dir(c)), "deploy") {
			prod = append(prod, c)
		}
	}
	var compose []string
	if len(prod) > 0 && len(hostEvidence) > 0 {
		add(PlatformComposeServer, prod...)
		add(PlatformComposeServer, hostEvidence...)
		compose = serverComposeFiles(s.src.Compose, prod)
	}

	if len(s.src.Kubernetes) > 0 || len(s.src.Helm) > 0 {
		add(PlatformKubernetes, append(slices.Clone(s.src.Helm), s.src.Kubernetes...)...)
	}
	if len(s.src.Serverless) > 0 {
		add(PlatformServerless, s.src.Serverless...)
	}
	runs := len(p.Functions) > 0
	for _, sv := range p.Services {
		runs = runs || sv.Kind == "app" || sv.Kind == "proxy"
	}
	if !runs {
		for _, d := range staticRoots {
			if _, err := os.Stat(filepath.Join(s.root, d, "index.html")); err == nil {
				add(PlatformStatic, path.Join(d, "index.html"))
				break
			}
		}
	}
	if len(s.src.Dockerfiles) > 0 && len(s.src.Compose) == 0 {
		add(PlatformContainer, s.src.Dockerfiles...)
	}

	if len(found) == 0 {
		return nil
	}
	cp := &CurrentPlatform{}
	for _, k := range hostingOrder {
		if ev, ok := found[k]; ok && cp.Kind == "" {
			cp.Kind, cp.Evidence = k, uniqSorted(ev)
			delete(found, k)
		}
	}
	if cp.Kind == PlatformComposeServer {
		cp.Compose = compose
	}
	kinds := make([]string, 0, len(found))
	for k := range found {
		kinds = append(kinds, k)
	}
	sort.Strings(kinds)
	for _, k := range kinds {
		cp.Also = append(cp.Also, Signal{Kind: k, Evidence: uniqSorted(found[k])})
	}
	if cp.Kind == "" { // only managed services (e.g. Supabase) without a known host
		cp.Kind = "unknown"
		cp.Evidence = []string{}
	}
	return cp
}

// HostComposeFiles returns the compose files a compose host should run, in `-f` order: the
// server's files when the app runs on a compose server today, else the shallowest primary compose
// file (docker-compose.yml / compose.yaml). Nil when the repository has no compose file.
func (p *Profile) HostComposeFiles() []string {
	if cp := p.CurrentPlatform; cp != nil && cp.Kind == PlatformComposeServer && len(cp.Compose) > 0 {
		return slices.Clone(cp.Compose)
	}
	files := slices.Clone(p.Sources.Compose)
	sort.SliceStable(files, func(i, j int) bool { return strings.Count(files[i], "/") < strings.Count(files[j], "/") })
	for _, f := range files {
		switch path.Base(f) {
		case "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml":
			return []string{f}
		}
	}
	if len(files) > 0 {
		return files[:1]
	}
	return nil
}

// serverComposeFiles returns the compose files a server runs, in `-f` order: for each production
// file, the base compose file of its directory first (docker-compose.yml or compose.yaml), when
// the production file is an override next to it.
func serverComposeFiles(all, prod []string) []string {
	var out []string
	for _, p := range prod {
		dir := path.Dir(p)
		for _, c := range all {
			if path.Dir(c) != dir || c == p || slices.Contains(prod, c) {
				continue
			}
			switch path.Base(c) {
			case "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml":
				if !slices.Contains(out, c) {
					out = append(out, c)
				}
			}
		}
		out = append(out, p)
	}
	return out
}
