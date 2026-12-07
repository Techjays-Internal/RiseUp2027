package build

import (
	"archive/zip"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

// FunctionPackage is a deployment zip built for a function service.
type FunctionPackage struct {
	Service string `json:"service"`
	Path    string `json:"path"` // absolute path of the zip
	SHA256  string `json:"sha256"`
	Bytes   int64  `json:"bytes"`
	Deps    string `json:"dependencies,omitempty"` // how dependencies were installed
}

// skipInPackage are never shipped inside a function package.
var skipInPackage = map[string]bool{
	".git": true, "__pycache__": true, ".pytest_cache": true, ".venv": true, "venv": true,
	".serverless": true, ".terraform": true, ".infra-pilot": true, "tests": true, "test": true,
}

// zipEpoch is the fixed modification time used for every entry: packages are byte-for-byte
// reproducible, so an unchanged function produces an unchanged plan.
var zipEpoch = time.Date(1980, 1, 1, 0, 0, 0, 0, time.UTC)

// Package builds deterministic zips for every function service into
// <DeployDir>/build/<service>/function.zip. Python requirements.txt and Node
// package.json dependencies found in the package directory are installed into the
// package; secrets (.env files) are never included.
func (b *Builder) Package(ctx context.Context, s *spec.Spec) ([]FunctionPackage, error) {
	var out []FunctionPackage
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) != "function" || sv.Function == nil {
			continue
		}
		src := filepath.Join(b.RepoDir, filepath.FromSlash(sv.Function.Package))
		if rel, err := filepath.Rel(b.RepoDir, src); err != nil || strings.HasPrefix(rel, "..") {
			return out, fmt.Errorf("service %s: function.package %q is outside the repository", sv.Name, sv.Function.Package)
		}
		if st, err := os.Stat(src); err != nil || !st.IsDir() {
			return out, fmt.Errorf("service %s: function.package %q is not a directory", sv.Name, sv.Function.Package)
		}
		dir := filepath.Join(b.DeployDir, "build", sv.Name)
		stage := filepath.Join(dir, "package")
		if err := os.RemoveAll(stage); err != nil {
			return out, err
		}
		if err := copyTree(src, stage); err != nil {
			return out, fmt.Errorf("service %s: %w", sv.Name, err)
		}
		deps, err := b.installDeps(ctx, stage, sv.Function.Runtime)
		if err != nil {
			return out, fmt.Errorf("service %s: dependencies: %w", sv.Name, err)
		}
		zipPath := filepath.Join(dir, "function.zip")
		sum, size, err := zipDir(stage, zipPath)
		if err != nil {
			return out, fmt.Errorf("service %s: %w", sv.Name, err)
		}
		abs, _ := filepath.Abs(zipPath)
		out = append(out, FunctionPackage{Service: sv.Name, Path: abs, SHA256: sum, Bytes: size, Deps: deps})
		fmt.Fprintf(b.log(), "==> packaged function %s: %s (%d bytes, %s)\n", sv.Name, zipPath, size, deps)
	}
	return out, nil
}

func (b *Builder) installDeps(ctx context.Context, stage, runtime string) (string, error) {
	switch {
	case strings.HasPrefix(runtime, "python") && exists(filepath.Join(stage, "requirements.txt")):
		_, err := b.run(ctx, execx.Cmd{Name: "python3", Args: []string{"-m", "pip", "install", "--quiet", "--no-cache-dir",
			"--disable-pip-version-check", "--target", stage, "-r", filepath.Join(stage, "requirements.txt")}, Timeout: 10 * time.Minute, Log: b.Log})
		return "pip requirements.txt", err
	case strings.HasPrefix(runtime, "nodejs") && exists(filepath.Join(stage, "package.json")):
		args := []string{"install", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund"}
		if exists(filepath.Join(stage, "package-lock.json")) {
			args[0] = "ci"
		}
		_, err := b.run(ctx, execx.Cmd{Name: "npm", Args: args, Dir: stage, Timeout: 10 * time.Minute, Log: b.Log})
		return "npm " + args[0] + " --omit=dev", err
	}
	return "none", nil
}

// copyTree copies src to dst, skipping caches, VCS data and secret env files.
func copyTree(src, dst string) error {
	return filepath.WalkDir(src, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		rel, _ := filepath.Rel(src, p)
		if d.IsDir() {
			if rel != "." && (skipInPackage[d.Name()] || d.Name() == "node_modules") {
				return filepath.SkipDir
			}
			return os.MkdirAll(filepath.Join(dst, rel), 0o750) // staging copy; zip entry modes are normalised in zipDir
		}
		if !d.Type().IsRegular() || isSecretFile(d.Name()) {
			return nil
		}
		return copyFile(p, filepath.Join(dst, rel))
	})
}

func isSecretFile(name string) bool {
	l := strings.ToLower(name)
	return l == ".env" || (strings.HasPrefix(l, ".env.") && !strings.HasSuffix(l, ".example"))
}

func copyFile(src, dst string) error {
	in, err := os.Open(src) // #nosec G304 -- regular file of the function package found by WalkDir (symlinks and .env files skipped)
	if err != nil {
		return err
	}
	defer in.Close()
	st, _ := in.Stat()
	out, err := os.OpenFile(dst, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, st.Mode().Perm()) // #nosec G304 -- destination in the package staging directory
	if err != nil {
		return err
	}
	if _, err := io.Copy(out, in); err != nil {
		_ = out.Close() // the copy error is returned
		return err
	}
	return out.Close()
}

// zipDir writes a reproducible zip: sorted entries, fixed timestamps, normalised modes.
func zipDir(dir, zipPath string) (string, int64, error) {
	var files []string
	err := filepath.WalkDir(dir, func(p string, d fs.DirEntry, err error) error {
		if err != nil {
			return err
		}
		if d.Type().IsRegular() {
			rel, _ := filepath.Rel(dir, p)
			files = append(files, filepath.ToSlash(rel))
		}
		return nil
	})
	if err != nil {
		return "", 0, err
	}
	sort.Strings(files)
	f, err := os.OpenFile(zipPath, os.O_CREATE|os.O_WRONLY|os.O_TRUNC, 0o600) // #nosec G304 -- <DeployDir>/build/<service>/function.zip, read by terraform as the same user
	if err != nil {
		return "", 0, err
	}
	defer f.Close() // error paths; the success path checks Close below
	zw := zip.NewWriter(f)
	for _, rel := range files {
		st, err := os.Stat(filepath.Join(dir, filepath.FromSlash(rel)))
		if err != nil {
			return "", 0, err
		}
		h := &zip.FileHeader{Name: rel, Method: zip.Deflate, Modified: zipEpoch}
		mode := fs.FileMode(0o644)
		if st.Mode().Perm()&0o111 != 0 {
			mode = 0o755
		}
		h.SetMode(mode)
		w, err := zw.CreateHeader(h)
		if err != nil {
			return "", 0, err
		}
		in, err := os.Open(filepath.Join(dir, filepath.FromSlash(rel))) // #nosec G304 -- regular file of the staging directory found by WalkDir
		if err != nil {
			return "", 0, err
		}
		_, err = io.Copy(w, in)
		_ = in.Close() // read-only
		if err != nil {
			return "", 0, err
		}
	}
	if err := zw.Close(); err != nil {
		return "", 0, err
	}
	if err := f.Close(); err != nil {
		return "", 0, err
	}
	b, err := os.ReadFile(zipPath) // #nosec G304 -- zip written above
	if err != nil {
		return "", 0, err
	}
	sum := sha256.Sum256(b)
	return hex.EncodeToString(sum[:]), int64(len(b)), nil
}

func exists(p string) bool { _, err := os.Stat(p); return err == nil }
