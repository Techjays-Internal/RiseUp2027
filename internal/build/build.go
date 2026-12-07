// Package build builds container images for services that have a build section
// and pushes them to the target registry (ECR on AWS). For source-only services
// (build.generate) the AI writes the Dockerfile, which is kept outside the
// repository, scanned for misconfigurations, and repaired on failure.
package build

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/llm"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

// Image is the result for one service.
type Image struct {
	Service    string        `json:"service"`
	Ref        string        `json:"ref"`
	Digest     string        `json:"image_id"`
	Took       time.Duration `json:"duration_ns"`
	Generated  bool          `json:"generated_dockerfile,omitempty"`
	Dockerfile string        `json:"dockerfile,omitempty"` // generated Dockerfile path (outside the repository)
	Attempts   int           `json:"attempts,omitempty"`   // generation attempts for generated Dockerfiles
	Notes      []string      `json:"notes,omitempty"`
}

// Runner executes external commands; replaceable in tests.
type Runner func(ctx context.Context, c execx.Cmd) (execx.Result, error)

// Builder pushes to an ECR-compatible registry.
type Builder struct {
	Cfg     *config.Config
	RepoDir string // application repository root
	Env     []string
	Log     io.Writer

	// Cloud is the target cloud: aws (ECR) or gcp (Artifact Registry, or local images on the emulator).
	Cloud string
	// Kubernetes: the images run on EKS, whose nodes pull from ECR by its standard host name.
	Kubernetes bool

	// For generated Dockerfiles.
	LLM        llm.Provider
	DeployDir  string        // deployments/<app>; generated files go to <DeployDir>/build/<service>/
	Profile    *scan.Profile // application profile (defaults to <DeployDir>/app-profile.json)
	MaxRetries int           // AI repairs after the first attempt (default 2)
	Run        Runner        // default execx.Run

	// MaxBundleBytes caps the compressed compose-host source bundle (0: MaxBundleBytes).
	MaxBundleBytes int64
}

func (b *Builder) run(ctx context.Context, c execx.Cmd) (execx.Result, error) {
	if b.Run != nil {
		return b.Run(ctx, c)
	}
	return execx.Run(ctx, c)
}

func (b *Builder) log() io.Writer {
	if b.Log == nil {
		return io.Discard
	}
	return b.Log
}

// Cloud returns the target cloud of the build ("aws" when unset).
func (b *Builder) cloud() string {
	if b.Cloud == "" {
		return "aws"
	}
	return b.Cloud
}

// localOnly reports whether images stay in the local Docker daemon (GCP emulator: no
// Artifact Registry; floci-gcp Cloud Run runs local images, verified 2026-12-03).
func (b *Builder) localOnly() bool {
	return b.cloud() == "gcp" && b.Cfg.Targets.GCP.Emulator
}

// Registry returns the registry prefix for the configured target.
func (b *Builder) Registry() string {
	if b.cloud() == "gcp" {
		g := b.Cfg.Targets.GCP
		if g.Emulator {
			return "infra-pilot"
		}
		return fmt.Sprintf("%s-docker.pkg.dev/%s", g.Region, g.Project)
	}
	a := b.Cfg.Targets.AWS
	if a.Emulator {
		// Floci path-style URIs: localhost:4566/<account>/<region>/<repo>
		return strings.TrimPrefix(strings.TrimPrefix(a.Endpoint, "http://"), "https://") + "/" + a.AccountID + "/" + a.Region
	}
	return fmt.Sprintf("%s.dkr.ecr.%s.amazonaws.com", a.AccountID, a.Region)
}

// Build builds and pushes every service with a build section.
func (b *Builder) Build(ctx context.Context, s *spec.Spec) ([]Image, error) {
	var svcs []spec.Service
	for _, sv := range s.Services {
		if s.RegistryImage(sv) { // static sites are uploaded files; a compose host builds its own images
			svcs = append(svcs, sv)
		}
	}
	if len(svcs) == 0 {
		return nil, nil
	}
	if b.cloud() == "aws" {
		for _, sv := range svcs {
			if err := b.ensureRepo(ctx, s.App+"/"+sv.Name); err != nil {
				return nil, err
			}
		}
		if err := b.login(ctx); err != nil {
			return nil, err
		}
	}
	// Build services concurrently (bounded): independent images, shared BuildKit cache.
	imgs := make([]Image, len(svcs))
	errs := make([]error, len(svcs))
	sem := make(chan struct{}, maxParallelBuilds)
	var wg sync.WaitGroup
	for i, sv := range svcs {
		wg.Add(1)
		go func(i int, sv spec.Service) {
			defer wg.Done()
			sem <- struct{}{}
			defer func() { <-sem }()
			imgs[i], errs[i] = b.buildOne(ctx, s, sv)
		}(i, sv)
	}
	wg.Wait()
	var out []Image
	for i := range svcs {
		if errs[i] != nil {
			return out, errs[i]
		}
		out = append(out, imgs[i])
	}
	return out, nil
}

// maxParallelBuilds bounds concurrent image builds to protect laptop memory.
const maxParallelBuilds = 3

// pushAttempts and pushBackoff bound retries of a failed image push (variables for tests).
var (
	pushAttempts = 6                // unstable links drop large layers for minutes at a time
	pushBackoff  = 20 * time.Second // waits 20s, 40s, … 100s between attempts
)

func (b *Builder) buildOne(ctx context.Context, s *spec.Spec, sv spec.Service) (Image, error) {
	start := time.Now()
	repo := s.App + "/" + sv.Name
	local := "infra-pilot/" + repo + ":build"
	img := Image{Service: sv.Name}
	if sv.Build.Generate {
		if err := b.generateAndBuild(ctx, sv, local, &img); err != nil {
			return img, fmt.Errorf("service %s: %w", sv.Name, err)
		}
	} else {
		ctxDir := filepath.Join(b.RepoDir, sv.Build.Context)
		dockerfile := filepath.Join(b.RepoDir, sv.Build.Dockerfile)
		if _, err := os.Stat(dockerfile); err != nil {
			return img, fmt.Errorf("service %s: dockerfile %s: %w", sv.Name, sv.Build.Dockerfile, err)
		}
		fmt.Fprintf(b.log(), "==> building %s (%s)\n", sv.Name, sv.Build.Dockerfile)
		if _, err := b.dockerBuild(ctx, local, dockerfile, ctxDir, sv.Build.Args); err != nil {
			return img, fmt.Errorf("service %s: %w", sv.Name, err)
		}
	}
	id, err := b.run(ctx, execx.Cmd{Name: "docker", Args: []string{"image", "inspect", "-f", "{{.Id}}", local}, Timeout: time.Minute})
	if err != nil {
		return img, err
	}
	img.Digest = strings.TrimSpace(id.Stdout)
	tag := strings.TrimPrefix(img.Digest, "sha256:")
	if len(tag) > 12 {
		tag = tag[:12] // content-addressed tag
	}
	img.Ref = b.Registry() + "/" + repo + ":" + tag
	steps := [][]string{{"tag", local, img.Ref}, {"push", img.Ref}}
	if b.localOnly() {
		steps = steps[:1] // the emulator runs the image from the local daemon
	}
	for _, args := range steps {
		// A push can drop mid-layer ("failed commit on ref", connection reset) when several images
		// upload at once; registry pushes are idempotent, so retry with backoff before failing.
		var err error
		for attempt := 1; attempt <= pushAttempts; attempt++ {
			if _, err = b.run(ctx, execx.Cmd{Name: "docker", Args: args, Timeout: 15 * time.Minute, Log: b.Log}); err == nil || args[0] != "push" || ctx.Err() != nil {
				break
			}
			fmt.Fprintf(b.log(), "    push failed (attempt %d/%d): retrying\n", attempt, pushAttempts)
			select {
			case <-ctx.Done():
			case <-time.After(time.Duration(attempt) * pushBackoff):
			}
		}
		if err != nil {
			return img, fmt.Errorf("service %s: %w", sv.Name, err)
		}
	}
	img.Ref = b.pullRef(img.Ref)
	img.Took = time.Since(start)
	return img, nil
}

// pullRef returns the reference a runtime pulls. Floci's EKS nodes mirror the standard ECR host
// name (<account>.dkr.ecr.<region>.amazonaws.com) to the emulator, not its path-style push URI.
func (b *Builder) pullRef(ref string) string {
	a := b.Cfg.Targets.AWS
	if b.cloud() != "aws" || !a.Emulator || !b.Kubernetes {
		return ref
	}
	prefix := b.Registry() + "/"
	if !strings.HasPrefix(ref, prefix) {
		return ref
	}
	return fmt.Sprintf("%s.dkr.ecr.%s.amazonaws.com/%s", a.AccountID, a.Region, strings.TrimPrefix(ref, prefix))
}

func (b *Builder) dockerBuild(ctx context.Context, tag, dockerfile, ctxDir string, buildArgs []spec.EnvVar) (execx.Result, error) {
	args := []string{"build", "--progress=plain", "-t", tag, "-f", dockerfile}
	for _, a := range buildArgs {
		args = append(args, "--build-arg", a.Name+"="+a.Value)
	}
	return b.run(ctx, execx.Cmd{Name: "docker", Args: append(args, ctxDir), Env: b.Env, Timeout: 30 * time.Minute, Log: b.Log})
}

func (b *Builder) aws(ctx context.Context, args ...string) (execx.Result, error) {
	return b.run(ctx, execx.Cmd{Name: "aws", Args: append(args, "--region", b.Cfg.Targets.AWS.Region), Env: config.AWSCLIRetryEnv(b.Env), Timeout: 2 * time.Minute})
}

func (b *Builder) ensureRepo(ctx context.Context, repo string) error {
	if _, err := b.aws(ctx, "ecr", "describe-repositories", "--repository-names", repo); err == nil {
		return nil
	}
	_, err := b.aws(ctx, "ecr", "create-repository", "--repository-name", repo,
		"--image-tag-mutability", "IMMUTABLE", "--image-scanning-configuration", "scanOnPush=true",
		"--encryption-configuration", "encryptionType=KMS")
	return err
}

func (b *Builder) login(ctx context.Context) error {
	pw, err := b.aws(ctx, "ecr", "get-login-password")
	if err != nil {
		return err
	}
	host := strings.SplitN(b.Registry(), "/", 2)[0]
	_, err = b.run(ctx, execx.Cmd{Name: "docker", Args: []string{"login", "--username", "AWS", "--password-stdin", host},
		Stdin: strings.NewReader(strings.TrimSpace(pw.Stdout)), Timeout: time.Minute})
	return err
}

// WriteVarFile writes the images map as a Terraform var file.
func WriteVarFile(path string, imgs []Image) error { return WriteVars(path, imgs, nil) }

// WriteVars writes images and function packages as a Terraform var file.
func WriteVars(path string, imgs []Image, pkgs []FunctionPackage) error {
	return WriteAllVars(path, imgs, pkgs, nil)
}

// WriteAllVars writes images, function packages and (compose-host) the source bundle as a Terraform
// var file. The bundle contributes bundle_key only (the one bundle variable generated main.tf may
// declare); its bucket comes from the Terraform configuration and its compose directory travels in
// the bundle (WorkdirMarker).
func WriteAllVars(path string, imgs []Image, pkgs []FunctionPackage, bundle *Bundle) error {
	m := map[string]string{}
	for _, i := range imgs {
		m[i.Service] = i.Ref
	}
	vars := map[string]any{"images": m}
	if len(pkgs) > 0 {
		f := map[string]string{}
		for _, p := range pkgs {
			f[p.Service] = p.Path
		}
		vars["function_packages"] = f
	}
	if bundle != nil {
		vars["bundle_key"] = bundle.Key
	}
	b, _ := json.MarshalIndent(vars, "", "  ")
	return os.WriteFile(path, b, 0o600) // run artefact, read only by terraform as the same user
}
