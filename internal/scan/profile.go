// Package scan analyses an application repository and produces a deterministic
// application profile: services, ports, datastores, languages and the NAMES of
// required environment variables. It never reads secret values (.env files).
package scan

import (
	"regexp"
	"strings"
)

// SchemaVersion is bumped whenever the Profile shape changes.
const SchemaVersion = "2"

// Profile is the deterministic description of a repository that later stages
// (spec, generate) use as AI context.
type Profile struct {
	SchemaVersion string      `json:"schema_version"`
	Repo          string      `json:"repo"`
	Services      []Service   `json:"services"`
	Datastores    []Datastore `json:"datastores"`
	Functions     []Function  `json:"functions,omitempty"`
	Languages     []string    `json:"languages"`
	Sources       Sources     `json:"sources"`
	EnvVarNames   []string    `json:"env_var_names"`
	Warnings      []string    `json:"warnings,omitempty"`
	// CurrentPlatform is where the application runs today (nil when nothing shows it).
	CurrentPlatform *CurrentPlatform `json:"current_platform,omitempty"`
}

// Service is a long-running workload (container or process).
type Service struct {
	Name        string     `json:"name"`
	Kind        string     `json:"kind"`   // app | datastore | proxy
	Origin      string     `json:"origin"` // compose | kubernetes | dockerfile | source
	Image       string     `json:"image,omitempty"`
	Dockerfile  string     `json:"dockerfile,omitempty"`
	BuildCtx    string     `json:"build_context,omitempty"`
	Ports       []int      `json:"ports,omitempty"`
	EnvVarNames []string   `json:"env_var_names,omitempty"`
	Env         []EnvValue `json:"env,omitempty"` // literal, non-secret values only
	DependsOn   []string   `json:"depends_on,omitempty"`
	Replicas    int        `json:"replicas,omitempty"`
	HealthPath  string     `json:"health_path,omitempty"` // from readiness/liveness probes
	// Files are repository files bind-mounted into the container (compose volumes), e.g. an nginx config.
	Files []FileMount `json:"files,omitempty"`
	// MissingBuildInputs lists COPY/ADD sources absent from the build context, e.g. build
	// outputs that a separate step (npm run build) must produce first.
	MissingBuildInputs []string `json:"missing_build_inputs,omitempty"`
	// Source describes how the service runs when the repository has no Dockerfile,
	// compose or Kubernetes definition (origin "source").
	Source *SourceInfo `json:"source,omitempty"`
}

// SourceInfo is derived from source code and dependency manifests only.
type SourceInfo struct {
	Language       string   `json:"language"`
	Framework      string   `json:"framework,omitempty"`
	RuntimeVersion string   `json:"runtime_version,omitempty"`
	Manifests      []string `json:"manifests"`               // dependency manifests in the app root
	Entry          string   `json:"entry,omitempty"`         // entry file, module or main class
	StartCommand   string   `json:"start_command,omitempty"` // declared start command, if any
	PortEvidence   string   `json:"port_evidence,omitempty"` // file:line, or "framework default"
	EnvEvidence    []string `json:"env_evidence,omitempty"`  // file:line where env names are read (first per name)
}

// FileMount is a repository file mounted into a container: Source is repo-relative, Path absolute.
type FileMount struct {
	Path   string `json:"path"`
	Source string `json:"source"`
}

// EnvValue is a literal, non-secret environment value from compose or Kubernetes.
type EnvValue struct {
	Name  string `json:"name"`
	Value string `json:"value"`
}

// Datastore is a database, cache or broker the application depends on.
type Datastore struct {
	Engine   string `json:"engine"` // postgres | mysql | mariadb | redis | mongodb | dynamodb | ...
	Version  string `json:"version,omitempty"`
	Category string `json:"category"` // relational | cache | document | key-value | queue
	Evidence string `json:"evidence"` // where it was detected
}

// Function is a serverless function definition.
type Function struct {
	Name    string `json:"name"`
	Runtime string `json:"runtime,omitempty"`
	Handler string `json:"handler,omitempty"`
	Trigger string `json:"trigger,omitempty"`
	Origin  string `json:"origin"`
}

// Sources lists the files each finding came from (repo-relative paths).
type Sources struct {
	Compose     []string `json:"compose,omitempty"`
	Kubernetes  []string `json:"kubernetes,omitempty"`
	Helm        []string `json:"helm_charts,omitempty"`
	Dockerfiles []string `json:"dockerfiles,omitempty"`
	Serverless  []string `json:"serverless,omitempty"`
	Manifests   []string `json:"manifests,omitempty"`
	EnvExamples []string `json:"env_examples,omitempty"`
}

type storeRule struct {
	engine, category string
	images           []string // image name fragments
}

var storeRules = []storeRule{
	{"postgres", "relational", []string{"postgres", "pgvector", "postgis", "timescale"}},
	{"mysql", "relational", []string{"mysql"}},
	{"mariadb", "relational", []string{"mariadb"}},
	{"sqlserver", "relational", []string{"mssql", "sqlserver"}},
	{"redis", "cache", []string{"redis", "valkey"}},
	{"memcached", "cache", []string{"memcached"}},
	{"mongodb", "document", []string{"mongo"}},
	{"rabbitmq", "queue", []string{"rabbitmq"}},
	{"kafka", "queue", []string{"kafka", "redpanda"}},
}

var proxyImages = []string{"nginx", "traefik", "envoy", "haproxy", "caddy"}

// imageName returns the image repository name without registry, tag or digest.
func imageName(image string) string {
	s := strings.ToLower(image)
	if i := strings.Index(s, "@"); i >= 0 {
		s = s[:i]
	}
	if i := strings.LastIndex(s, "/"); i >= 0 {
		s = s[i+1:]
	}
	if i := strings.Index(s, ":"); i >= 0 {
		s = s[:i]
	}
	return s
}

var versionRx = regexp.MustCompile(`^(\d+(\.\d+)*)`)

// imageVersion extracts a leading numeric version from the image tag ("16-alpine" -> "16").
func imageVersion(image string) string {
	s := image
	if i := strings.Index(s, "@"); i >= 0 {
		s = s[:i]
	}
	i := strings.LastIndex(s, ":")
	if i < 0 || strings.Contains(s[i:], "/") {
		return ""
	}
	tag := s[i+1:]
	// pgvector tags look like "pg16"
	tag = strings.TrimPrefix(tag, "pg")
	return versionRx.FindString(tag)
}

// classifyImage returns (kind, datastore) for a container image.
func classifyImage(image string) (string, *Datastore) {
	name := imageName(image)
	if name == "" {
		return "app", nil
	}
	for _, r := range storeRules {
		for _, frag := range r.images {
			if strings.Contains(name, frag) {
				return "datastore", &Datastore{Engine: r.engine, Version: imageVersion(image), Category: r.category}
			}
		}
	}
	for _, p := range proxyImages {
		if strings.HasPrefix(name, p) {
			return "proxy", nil
		}
	}
	return "app", nil
}

// dependencyRules map library names found in language manifests to datastores.
var dependencyRules = []struct {
	needle, engine, category string
}{
	{"postgresql", "postgres", "relational"}, // maven org.postgresql:postgresql
	{"psycopg", "postgres", "relational"},
	{"\"pg\"", "postgres", "relational"}, // npm
	{"pgx", "postgres", "relational"},
	{"mysql-connector", "mysql", "relational"},
	{"mysql2", "mysql", "relational"},
	{"pymysql", "mysql", "relational"},
	{"mariadb", "mariadb", "relational"},
	{"ioredis", "redis", "cache"},
	{"jedis", "redis", "cache"},
	{"spring-boot-starter-data-redis", "redis", "cache"},
	{"mongoose", "mongodb", "document"},
	{"pymongo", "mongodb", "document"},
	{"pynamodb", "dynamodb", "key-value"},
}
