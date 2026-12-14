// Package spec defines deploy.yaml: the cloud-agnostic, human-reviewable
// deployment specification that the AI drafts and Terraform is generated from.
package spec

import (
	_ "embed"
	"fmt"
	"os"
	"regexp"
	"slices"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

const APIVersion = "infra-pilot/v1"

//go:embed schema.json
var Schema []byte

type Spec struct {
	APIVersion  string      `yaml:"apiVersion" json:"apiVersion"`
	App         string      `yaml:"app" json:"app"`
	Environment string      `yaml:"environment" json:"environment"`
	Target      Target      `yaml:"target" json:"target"`
	Services    []Service   `yaml:"services" json:"services"`
	Datastores  []Datastore `yaml:"datastores,omitempty" json:"datastores"`
	Secrets     []Secret    `yaml:"secrets,omitempty" json:"secrets"`
	Resources   []Resource  `yaml:"resources,omitempty" json:"resources"`
	Notes       []string    `yaml:"notes,omitempty" json:"notes"`
}

// Runtimes supported by infra-pilot. A service runs on the target runtime unless it sets its own.
//   - serverless-container: ECS Fargate / Cloud Run (one container service per spec service)
//   - vm, kubernetes, function: EC2/Compute Engine, EKS/GKE, Lambda/Cloud Functions
//   - compose-host (AWS): the app's own docker compose on one EC2 host (module ec2-compose-host)
//   - static: ready-to-serve files in a private bucket behind a CDN (S3 + CloudFront, GCS + Cloud CDN)
var Runtimes = []string{"serverless-container", "vm", "kubernetes", "function", "compose-host", "static"}

// awsOnlyRuntimes have library modules on AWS only.
var awsOnlyRuntimes = []string{"compose-host"}

// RegistryImage reports whether infra-pilot builds a service's build section into an image in
// the target registry. Static sites are uploaded files, and a compose host builds its own images
// from the source bundle with docker compose.
func (s *Spec) RegistryImage(sv Service) bool {
	rt := s.EffectiveRuntime(sv)
	return sv.Build != nil && rt != "static" && rt != "compose-host"
}

// Resource is a non-compute building block the application uses.
type Resource struct {
	Name string `yaml:"name" json:"name"`
	// Kind: queue | topic | bucket | cdn | table | ml-endpoint
	Kind string `yaml:"kind" json:"kind"`
	// Origin (cdn only): bucket:<resource name> | service:<service name>
	Origin string `yaml:"origin,omitempty" json:"origin"`
	// Fifo (queue only): ordered, exactly-once queue.
	Fifo bool `yaml:"fifo,omitempty" json:"fifo"`
	// Subscribers (topic only): queue:<resource name> entries fanned out from the topic.
	Subscribers []string `yaml:"subscribers,omitempty" json:"subscribers"`
	// HashKey (table only): partition key attribute name.
	HashKey string `yaml:"hash_key,omitempty" json:"hash_key"`
	// ModelImage (ml-endpoint only): inference container image.
	ModelImage string `yaml:"model_image,omitempty" json:"model_image"`
	// InstanceType (ml-endpoint only), e.g. ml.t2.medium or n1-standard-2.
	InstanceType string `yaml:"instance_type,omitempty" json:"instance_type"`
}

// Function describes a service deployed as a function (runtime: function).
type Function struct {
	Handler string `yaml:"handler" json:"handler"` // e.g. handler.create (Python module.function)
	Runtime string `yaml:"runtime" json:"runtime"` // e.g. python3.13, nodejs22.x
	Trigger string `yaml:"trigger" json:"trigger"` // http | queue | schedule
	Package string `yaml:"package" json:"package"` // repo-relative directory packaged as the deployment zip
	// Queue (trigger queue): resource name of the queue. Schedule (trigger schedule): cron or rate expression.
	Queue    string `yaml:"queue,omitempty" json:"queue"`
	Schedule string `yaml:"schedule,omitempty" json:"schedule"`
	// Path and Method (trigger http): route, e.g. "/todos" and "POST".
	Path   string `yaml:"path,omitempty" json:"path"`
	Method string `yaml:"method,omitempty" json:"method"`
}

// EffectiveRuntime returns the runtime a service runs on.
func (s *Spec) EffectiveRuntime(sv Service) string {
	if sv.Runtime != "" {
		return sv.Runtime
	}
	return s.Target.Runtime
}

// RuntimesUsed returns the distinct runtimes used by the spec's services.
func (s *Spec) RuntimesUsed() []string {
	seen := map[string]bool{}
	var out []string
	for _, sv := range s.Services {
		r := s.EffectiveRuntime(sv)
		if !seen[r] {
			seen[r] = true
			out = append(out, r)
		}
	}
	sort.Strings(out)
	return out
}

type Target struct {
	Cloud   string `yaml:"cloud" json:"cloud"`     // aws | gcp
	Runtime string `yaml:"runtime" json:"runtime"` // one of Runtimes
	Region  string `yaml:"region,omitempty" json:"region"`
	// ComposeFiles (runtime compose-host): repo-relative compose files the host runs, in `-f`
	// order. Set by infra-pilot from the scanner's current-platform evidence, not by the AI.
	ComposeFiles []string `yaml:"compose_files,omitempty" json:"compose_files,omitempty"`
	// ComposeProfiles (runtime compose-host): compose profiles to enable; empty = default services.
	ComposeProfiles []string `yaml:"compose_profiles,omitempty" json:"compose_profiles,omitempty"`
}

type Service struct {
	Name string `yaml:"name" json:"name"`
	// Runtime overrides the target runtime for this service (empty = target runtime).
	Runtime    string    `yaml:"runtime,omitempty" json:"runtime"`
	Function   *Function `yaml:"function,omitempty" json:"function"` // runtime function only
	Image      string    `yaml:"image,omitempty" json:"image"`       // prebuilt image; empty when build is set
	Build      *Build    `yaml:"build,omitempty" json:"build"`
	Port       int       `yaml:"port,omitempty" json:"port"`
	Public     bool      `yaml:"public,omitempty" json:"public"`
	HealthPath string    `yaml:"health_path,omitempty" json:"health_path"`
	CPU        int       `yaml:"cpu" json:"cpu"`
	Memory     int       `yaml:"memory" json:"memory"`
	Replicas   int       `yaml:"replicas" json:"replicas"`
	Command    []string  `yaml:"command,omitempty" json:"command"`
	Env        []EnvVar  `yaml:"env,omitempty" json:"env"`
	SecretEnv  []EnvVar  `yaml:"secret_env,omitempty" json:"secret_env"` // value: secret:<name> | datastore:<name>.url | datastore:<name>.password
	// Files are repository files mounted read-only into the container (Kubernetes: a ConfigMap),
	// e.g. an nginx ingress configuration. Copied by infra-pilot next to the Terraform.
	Files []File `yaml:"files,omitempty" json:"files"`
}

type Build struct {
	Context    string `yaml:"context" json:"context"`
	Dockerfile string `yaml:"dockerfile,omitempty" json:"dockerfile"` // repo-relative; empty when generate is true
	// Generate asks infra-pilot to write the Dockerfile (source-only services). The generated
	// file lives in deployments/<app>/build/<service>/Dockerfile, never inside the repository.
	Generate bool `yaml:"generate,omitempty" json:"generate"`
	// Args are passed as `docker build --build-arg NAME=VALUE` (non-secret build-time values,
	// e.g. a public API URL baked into a frontend bundle). Never put secrets here.
	Args []EnvVar `yaml:"args,omitempty" json:"args"`
}

type File struct {
	Path   string `yaml:"path" json:"path"`     // absolute path inside the container
	Source string `yaml:"source" json:"source"` // repo-relative file
}

type EnvVar struct {
	Name  string `yaml:"name" json:"name"`
	Value string `yaml:"value" json:"value"`
}

type Datastore struct {
	Name     string `yaml:"name" json:"name"`
	Engine   string `yaml:"engine" json:"engine"`         // postgres | mysql | mariadb | redis
	Version  string `yaml:"version" json:"version"`       // major version
	Mode     string `yaml:"mode" json:"mode"`             // managed (RDS/ElastiCache) | container (runs as a service)
	Image    string `yaml:"image,omitempty" json:"image"` // container mode only
	Database string `yaml:"database,omitempty" json:"database"`
	Username string `yaml:"username,omitempty" json:"username"`
}

type Secret struct {
	Name   string `yaml:"name" json:"name"`
	Length int    `yaml:"length" json:"length"`
}

// Fargate CPU -> allowed memory (MiB).
var fargate = map[int][]int{
	256:  {512, 1024, 2048},
	512:  {1024, 2048, 3072, 4096},
	1024: {2048, 3072, 4096, 5120, 6144, 7168, 8192},
	2048: {4096, 5120, 6144, 7168, 8192, 9216, 10240, 11264, 12288, 13312, 14336, 15360, 16384},
	4096: {8192, 9216, 10240, 11264, 12288, 13312, 14336, 15360, 16384, 17408, 18432, 19456, 20480, 21504, 22528, 23552, 24576, 25600, 26624, 27648, 28672, 29696, 30720},
}

var (
	dnsName = regexp.MustCompile(`^[a-z][a-z0-9-]{0,38}[a-z0-9]$`)
	envName = regexp.MustCompile(`^[A-Za-z_][A-Za-z0-9_]*$`)
	ref     = regexp.MustCompile(`^(secret:([a-z0-9-]+)|datastore:([a-z0-9-]+)\.(url|password|host))$`)
	// resourceRef is a non-secret reference to a resource attribute, usable in env values.
	resourceRef = regexp.MustCompile(`^resource:([a-z0-9-]+)\.(url|arn|name|id|endpoint|domain)$`)
	// Plain env values must not carry credentials.
	secretName = regexp.MustCompile(`(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)`)
)

// Validate checks the spec for structural and safety errors. It returns all problems at once.
func (s *Spec) Validate() error {
	var errs []string
	add := func(f string, a ...any) { errs = append(errs, fmt.Sprintf(f, a...)) }

	s.validateTarget(add)

	names := map[string]string{}
	unique := func(kind, n string) {
		if prev, ok := names[n]; ok {
			add("%s %q duplicates a %s name", kind, n, prev)
		}
		names[n] = kind
	}
	secrets := s.validateSecrets(add)
	stores := s.validateDatastores(add, unique)
	resources := s.validateResources(add, unique)
	for _, sv := range s.Services {
		unique("service", sv.Name)
		s.validateService(sv, resources, secrets, stores, add)
	}
	if len(errs) > 0 {
		sort.Strings(errs)
		return fmt.Errorf("deploy spec is invalid: %s", strings.Join(errs, "; ")) // one line: run summaries show only the first line
	}
	return nil
}

// validateTarget checks the header and target: apiVersion, app, environment, cloud, runtimes,
// compose files, and that there is a service.
func (s *Spec) validateTarget(add func(string, ...any)) {
	if s.APIVersion != APIVersion {
		add("apiVersion must be %q", APIVersion)
	}
	if !dnsName.MatchString(s.App) {
		add("app %q must be lowercase letters, digits and hyphens", s.App)
	}
	if s.Environment == "" {
		add("environment is required")
	}
	switch s.Target.Cloud {
	case "aws", "gcp":
	default:
		add("target.cloud must be aws or gcp")
	}
	if !containsStr(Runtimes, s.Target.Runtime) {
		add("target.runtime must be one of %s", strings.Join(Runtimes, ", "))
	}
	used := append(s.RuntimesUsed(), s.Target.Runtime)
	for _, rt := range used {
		if s.Target.Cloud != "aws" && containsStr(awsOnlyRuntimes, rt) {
			add("runtime %s is only available on aws", rt)
			break
		}
	}
	if slices.Contains(used, "compose-host") {
		if len(s.Target.ComposeFiles) == 0 {
			add("runtime compose-host needs target.compose_files (the compose files the host runs)")
		}
		for _, f := range s.Target.ComposeFiles {
			if f == "" || strings.HasPrefix(f, "/") || slices.Contains(strings.Split(f, "/"), "..") {
				add("target.compose_files: %q must be a repo-relative path inside the repository", f)
			}
		}
	}
	if len(s.Services) == 0 {
		add("at least one service is required")
	}
}

// validateSecrets checks the generated secrets and returns their names.
func (s *Spec) validateSecrets(add func(string, ...any)) map[string]bool {
	secrets := map[string]bool{}
	for _, x := range s.Secrets {
		if !dnsName.MatchString(x.Name) {
			add("secret %q: invalid name", x.Name)
		}
		if x.Length < 16 || x.Length > 128 {
			add("secret %q: length must be 16-128", x.Name)
		}
		secrets[x.Name] = true
	}
	return secrets
}

// validateDatastores checks the datastores and returns them by name.
func (s *Spec) validateDatastores(add func(string, ...any), unique func(kind, n string)) map[string]Datastore {
	stores := map[string]Datastore{}
	for _, d := range s.Datastores {
		unique("datastore", d.Name)
		stores[d.Name] = d
		if !dnsName.MatchString(d.Name) {
			add("datastore %q: invalid name", d.Name)
		}
		switch d.Engine {
		case "postgres", "mysql", "mariadb", "redis", "mongodb":
		default:
			add("datastore %q: engine must be postgres, mysql, mariadb or redis", d.Name)
		}
		switch d.Mode {
		case "managed":
			if d.Engine == "mongodb" {
				add("datastore %q: mongodb is supported only in container mode", d.Name)
			}
		case "container":
			if d.Image == "" {
				add("datastore %q: container mode needs image", d.Name)
			}
		default:
			add("datastore %q: mode must be managed or container", d.Name)
		}
		if d.Version == "" {
			add("datastore %q: version is required", d.Name)
		}
	}
	return stores
}

// validateResources checks the managed resources (queues, topics, buckets, cdn, tables, ML
// endpoints) and returns them by name.
func (s *Spec) validateResources(add func(string, ...any), unique func(kind, n string)) map[string]Resource {
	resources := map[string]Resource{}
	for _, x := range s.Resources {
		unique("resource", x.Name)
		resources[x.Name] = x
	}
	serviceNames := map[string]bool{}
	for _, sv := range s.Services {
		serviceNames[sv.Name] = true
	}
	for _, x := range s.Resources {
		p := fmt.Sprintf("resource %q", x.Name)
		if !dnsName.MatchString(x.Name) {
			add("%s: invalid name", p)
		}
		switch x.Kind {
		case "queue", "topic", "bucket", "table":
		case "cdn":
			kind, target, ok := strings.Cut(x.Origin, ":")
			switch {
			case !ok:
				add("%s: cdn origin must be bucket:<name> or service:<name>", p)
			case kind == "bucket":
				if r, found := resources[target]; !found || r.Kind != "bucket" {
					add("%s: cdn origin bucket %q is not a bucket resource", p, target)
				}
			case kind == "service":
				if !serviceNames[target] {
					add("%s: cdn origin service %q does not exist", p, target)
				}
			default:
				add("%s: cdn origin must be bucket:<name> or service:<name>", p)
			}
		case "ml-endpoint":
			if x.ModelImage == "" {
				add("%s: ml-endpoint needs model_image", p)
			}
		default:
			add("%s: kind must be queue, topic, bucket, cdn, table or ml-endpoint", p)
		}
		if x.Kind != "cdn" && x.Origin != "" {
			add("%s: origin is only valid for cdn", p)
		}
		if x.Kind != "queue" && x.Fifo {
			add("%s: fifo is only valid for queue", p)
		}
		if x.Kind == "table" && x.HashKey == "" {
			add("%s: table needs hash_key", p)
		}
		for _, sub := range x.Subscribers {
			name, ok := strings.CutPrefix(sub, "queue:")
			if x.Kind != "topic" {
				add("%s: subscribers are only valid for topic", p)
				break
			}
			if q, found := resources[name]; !ok || !found || q.Kind != "queue" {
				add("%s: subscriber %q must be queue:<queue resource>", p, sub)
			}
		}
	}
	return resources
}

// validateService checks one service against the runtime, resources, secrets and datastores.
func (s *Spec) validateService(sv Service, resources map[string]Resource, secrets map[string]bool, stores map[string]Datastore, add func(string, ...any)) {
	p := fmt.Sprintf("service %q", sv.Name)
	if !dnsName.MatchString(sv.Name) {
		add("%s: invalid name (lowercase, digits, hyphens; max 40)", p)
	}
	rt := s.EffectiveRuntime(sv)
	if sv.Runtime != "" && !containsStr(Runtimes, sv.Runtime) {
		add("%s: runtime must be one of %s", p, strings.Join(Runtimes, ", "))
	}
	switch rt {
	case "function":
		validateFunction(sv, resources, p, add)
	case "static":
		validateStatic(sv, s.Resources, p, add)
	default:
		if sv.Function != nil {
			add("%s: function is only valid for runtime function", p)
		}
		if (sv.Image == "") == (sv.Build == nil) {
			add("%s: set exactly one of image or build", p)
		}
	}
	if rt == "compose-host" && sv.Build != nil && sv.Build.Generate {
		add("%s: compose-host builds images from the repository's own Dockerfiles; build.generate is not available", p)
	}
	if rt == "static" {
		// checked by validateStatic: build.context is the directory of the site files
	} else if sv.Build != nil && sv.Build.Generate && (sv.Build.Context == "" || sv.Build.Dockerfile != "") {
		add("%s: build.generate needs a context and an empty dockerfile", p)
	} else if sv.Build != nil && !sv.Build.Generate && (sv.Build.Context == "" || sv.Build.Dockerfile == "") {
		add("%s: build needs context and dockerfile", p)
	}
	for _, f := range sv.Files {
		if !strings.HasPrefix(f.Path, "/") || f.Source == "" || strings.HasPrefix(f.Source, "/") || slices.Contains(strings.Split(f.Source, "/"), "..") {
			add("%s: files need an absolute container path and a repo-relative source inside the repository", p)
		}
	}
	if sv.Port < 0 || sv.Port > 65535 {
		add("%s: invalid port", p)
	}
	if sv.Public && sv.Port == 0 && rt != "function" && rt != "static" {
		add("%s: public services need a port", p)
	}
	if rt == "serverless-container" && s.Target.Cloud == "aws" {
		if mems, ok := fargate[sv.CPU]; !ok || !contains(mems, sv.Memory) {
			add("%s: cpu=%d memory=%d is not a valid Fargate size", p, sv.CPU, sv.Memory)
		}
	}
	if sv.Replicas < 1 || sv.Replicas > 10 {
		add("%s: replicas must be 1-10", p)
	}
	for _, e := range sv.Env {
		if !envName.MatchString(e.Name) {
			add("%s: invalid env name %q", p, e.Name)
		}
		if secretName.MatchString(e.Name) && e.Value != "" && !isNonSecretSetting(e.Name) {
			add("%s: env %q looks like a secret; move it to secret_env", p, e.Name)
		}
		if strings.HasPrefix(e.Value, "resource:") {
			m := resourceRef.FindStringSubmatch(e.Value)
			if m == nil {
				add("%s: env %q must reference resource:<name>.url|arn|name|id|endpoint|domain", p, e.Name)
			} else if _, ok := resources[m[1]]; !ok {
				add("%s: env %q references unknown resource %q", p, e.Name, m[1])
			}
		}
	}
	for _, e := range sv.SecretEnv {
		m := ref.FindStringSubmatch(e.Value)
		if m == nil {
			add("%s: secret_env %q must reference secret:<name> or datastore:<name>.url|password|host", p, e.Name)
			continue
		}
		if m[2] != "" && !secrets[m[2]] {
			add("%s: secret_env %q references unknown secret %q", p, e.Name, m[2])
		}
		if m[3] != "" {
			if _, ok := stores[m[3]]; !ok {
				add("%s: secret_env %q references unknown datastore %q", p, e.Name, m[3])
			}
		}
	}
}

// validateStatic checks a static site: ready-to-serve files (build.context = their directory, no
// Dockerfile, nothing generated), no image or port, served by a cdn whose origin is a bucket.
func validateStatic(sv Service, resources []Resource, p string, add func(string, ...any)) {
	if sv.Image != "" || sv.Function != nil || len(sv.Files) > 0 || len(sv.Command) > 0 {
		add("%s: a static site has no image, function, files or command", p)
	}
	if sv.Build == nil || sv.Build.Context == "" || sv.Build.Dockerfile != "" || sv.Build.Generate || len(sv.Build.Args) > 0 {
		add("%s: runtime static needs build.context = the directory of the site files (dockerfile empty, generate false, no args)", p)
	} else if strings.HasPrefix(sv.Build.Context, "/") || slices.Contains(strings.Split(sv.Build.Context, "/"), "..") {
		add("%s: build.context must be a repo-relative directory inside the repository", p)
	}
	if sv.Port != 0 {
		add("%s: a static site has no port (port 0)", p)
	}
	cdn := false
	for _, r := range resources {
		cdn = cdn || (r.Kind == "cdn" && strings.HasPrefix(r.Origin, "bucket:"))
	}
	if !cdn {
		add("%s: runtime static needs a bucket resource and a cdn resource with origin bucket:<name>", p)
	}
}

func validateFunction(sv Service, resources map[string]Resource, p string, add func(string, ...any)) {
	f := sv.Function
	if f == nil {
		add("%s: runtime function needs a function block", p)
		return
	}
	if sv.Image != "" || sv.Build != nil {
		add("%s: functions are packaged from function.package, not image or build", p)
	}
	if f.Handler == "" || f.Runtime == "" || f.Package == "" {
		add("%s: function needs handler, runtime and package", p)
	}
	if strings.Contains(f.Package, "..") || strings.HasPrefix(f.Package, "/") {
		add("%s: function.package must be a repo-relative path", p)
	}
	switch f.Trigger {
	case "http":
	case "queue":
		if q, ok := resources[f.Queue]; !ok || q.Kind != "queue" {
			add("%s: queue trigger needs function.queue naming a queue resource", p)
		}
	case "schedule":
		if f.Schedule == "" {
			add("%s: schedule trigger needs function.schedule", p)
		}
	default:
		add("%s: function.trigger must be http, queue or schedule", p)
	}
}

func containsStr(a []string, v string) bool {
	for _, x := range a {
		if x == v {
			return true
		}
	}
	return false
}

// isNonSecretSetting allows configuration names that merely mention a secret-like word.
func isNonSecretSetting(name string) bool {
	n := strings.ToUpper(name)
	for _, suffix := range []string{"_ENABLED", "_SECURE", "_DOMAIN", "_PATH", "_FILE", "_TTL", "_EXPIRY", "_EXPIRES_IN"} {
		if strings.HasSuffix(n, suffix) {
			return true
		}
	}
	return false
}

func contains(a []int, v int) bool {
	for _, x := range a {
		if x == v {
			return true
		}
	}
	return false
}

// Load reads deploy.yaml.
func Load(path string) (*Spec, error) {
	b, err := os.ReadFile(path) // #nosec G304 -- deploy.yaml path of the deployment
	if err != nil {
		return nil, err
	}
	s := &Spec{}
	dec := yaml.NewDecoder(strings.NewReader(string(b)))
	dec.KnownFields(true)
	if err := dec.Decode(s); err != nil {
		return nil, fmt.Errorf("%s: %w", path, err)
	}
	return s, nil
}

// Save writes deploy.yaml with a header explaining its role.
func (s *Spec) Save(path string) error {
	b, err := yaml.Marshal(s)
	if err != nil {
		return err
	}
	header := "# deploy.yaml: deployment specification drafted by infra-pilot and reviewed by an engineer.\n" +
		"# Edit freely, then run `infra-pilot generate` to regenerate Terraform from it.\n"
	return os.WriteFile(path, append([]byte(header), b...), 0o644) // #nosec G306 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate)
}

// FargateFloor raises a Fargate cpu/memory pair to at least minCPU/minMemory and returns a valid
// pair: the smallest cpu >= both cpus whose memory range reaches max(memory, minMemory), with the
// smallest valid memory >= that value. Sizes are never lowered.
func FargateFloor(cpu, memory, minCPU, minMemory int) (int, int) {
	want := max(memory, minMemory)
	for _, c := range []int{256, 512, 1024, 2048, 4096} {
		if c < cpu || c < minCPU {
			continue
		}
		for _, m := range fargate[c] {
			if m >= want {
				return c, m
			}
		}
	}
	return cpu, memory // beyond the largest Fargate size: leave it for Validate to report
}
