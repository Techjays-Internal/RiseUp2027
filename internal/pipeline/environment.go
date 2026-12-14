package pipeline

import (
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"strings"

	"infra-pilot/internal/config"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
)

// Environments (see config.Environment and docs/ENVIRONMENTS.md). dev keeps deployments/<app>/;
// any other environment is its own deployment, deployments/<app>-<env>/, with its own state key
// (<app>-<env>/<env>/terraform.tfstate), run history and resource names, so staging lives next to
// dev in the same account and a destroy of one never touches the other.

// profile returns the environment profile of a spec (zero value for unknown environments).
func (p *P) profile(s *spec.Spec) *config.Environment {
	e, _ := p.Cfg.Profile(s.Environment)
	return &e
}

// applyProfile raises the spec to its environment's floor (deterministic, not the AI's choice).
func (p *P) applyProfile(s *spec.Spec) []string {
	return generate.ApplyProfile(s, *p.profile(s), generate.RealAWS(p.Cfg, s))
}

// BaseSpecPath returns the deploy.yaml of the dev deployment a non-dev deployment derives from
// ("" when this is the dev deployment or the dev deployment has no spec).
func (p *P) BaseSpecPath(env string) string {
	base := config.BaseApp(p.App, env)
	if base == p.App {
		return ""
	}
	path := filepath.Join(p.Cfg.Root, "deployments", base, "deploy.yaml")
	if !fileExists(path) {
		return ""
	}
	return path
}

// deriveSpec drafts a non-dev spec from the reviewed dev spec of the same app (promotion: the same
// services, images and modules, raised to the environment's profile) instead of asking the AI for a
// new, possibly different, architecture. ok is false when there is no dev spec to derive from.
func (p *P) deriveSpec(env string) (*spec.Spec, bool, error) {
	path := p.BaseSpecPath(env)
	if path == "" {
		return nil, false, nil
	}
	base := config.BaseApp(p.App, env)
	s, err := spec.Load(path)
	if err != nil {
		return nil, true, err
	}
	p.step("deriving %s from the reviewed %s spec %s", rel(p.Cfg.Root, p.SpecPath()), s.Environment, rel(p.Cfg.Root, path))
	RenameSpec(s, base, p.App, env)
	s.Notes = append(s.Notes, fmt.Sprintf("Derived from deployments/%s/deploy.yaml (environment %s) for environment %s: same services and modules, raised to the %s profile.", base, s.Environment, env, env))
	s.Notes = append(s.Notes, p.applyProfile(s)...)
	if err := s.Validate(); err != nil {
		return nil, true, fmt.Errorf("derived %s spec is invalid: %w", env, err)
	}
	if err := os.MkdirAll(p.DeployDir(), 0o755); err != nil { // #nosec G301 -- deployment directory in the repository
		return nil, true, err
	}
	// The scan profile, the target decision and generated Dockerfiles belong to the same app.
	baseDir := filepath.Dir(path)
	for _, f := range []string{"app-profile.json", "target-decision.json"} {
		if src := filepath.Join(baseDir, f); fileExists(src) {
			_ = copyFile(src, filepath.Join(p.DeployDir(), f), permOf(src))
		}
	}
	if err := copyTree(filepath.Join(baseDir, "build"), filepath.Join(p.DeployDir(), "build")); err != nil {
		return nil, true, err
	}
	if err := s.Save(p.SpecPath()); err != nil {
		return nil, true, err
	}
	for _, n := range s.Notes {
		fmt.Fprintf(p.Out, "    note: %s\n", n)
	}
	return s, true, nil
}

// RenameSpec moves a spec to another deployment name and environment: service discovery names
// (<service>.<app>.local) follow the new name, so the two deployments never share a namespace.
func RenameSpec(s *spec.Spec, from, to, env string) {
	s.App, s.Environment = to, env
	if from == to {
		return
	}
	old, repl := "."+from+".local", "."+to+".local"
	for i := range s.Services {
		for j := range s.Services[i].Env {
			s.Services[i].Env[j].Value = strings.ReplaceAll(s.Services[i].Env[j].Value, old, repl)
		}
	}
}

// resolveAccount fills the AWS account ID from the caller identity when it is not configured.
var resolveAccount = target.ResolveAccount

func datastoreNames(s *spec.Spec) []string {
	var out []string
	for _, d := range s.Datastores {
		out = append(out, d.Name)
	}
	return out
}

// copyTree copies a directory tree (missing source: nothing to do).
func copyTree(src, dst string) error {
	if _, err := os.Stat(src); err != nil {
		return nil
	}
	return filepath.WalkDir(src, func(path string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		r, _ := filepath.Rel(src, path)
		target := filepath.Join(dst, r)
		if d.IsDir() {
			return os.MkdirAll(target, 0o755) // #nosec G301 -- repository source file (Terraform/YAML/docs) meant to be reviewed and committed; holds no secret values (gitleaks gate) (generated Dockerfiles)
		}
		if !d.Type().IsRegular() {
			return nil // symlinks are not followed
		}
		return copyFile(path, target, permOf(path))
	})
}
