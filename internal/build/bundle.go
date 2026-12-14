package build

// Source bundles for the compose-host runtime (module aws/ec2-compose-host): the host downloads a
// tar.gz of the application from S3 and runs `docker compose up --build` on it. infra-pilot builds
// the bundle deterministically before the plan (same content, same SHA-256, same S3 key) and passes
// bundle_key to Terraform; the compose directory travels in the bundle (WorkdirMarker). The upload
// goes to the bundle bucket of the plan: before apply when the bucket exists, else right after the
// apply (the host's first boot waits for the object).

import (
	"archive/tar"
	"compress/gzip"
	"errors"
	"fmt"
	"io"
	"io/fs"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"
	"time"

	"gopkg.in/yaml.v3"

	"infra-pilot/internal/spec"
)

// ComposeHostRuntime is the runtime whose services run with docker compose on one EC2 host.
const ComposeHostRuntime = "compose-host"

// ComposeHost reports whether the spec deploys with the compose-host runtime (target or any service).
func ComposeHost(s *spec.Spec) bool {
	if s.Target.Runtime == ComposeHostRuntime {
		return true
	}
	for _, sv := range s.Services {
		if s.EffectiveRuntime(sv) == ComposeHostRuntime {
			return true
		}
	}
	return false
}

// ComposeHostName is the ec2-compose-host `name` of the app: the host reads its .env from the SSM
// parameters under /<name>/.
func ComposeHostName(s *spec.Spec) string { return s.App }

const (
	// MaxBundleBytes is the largest compressed bundle infra-pilot uploads.
	MaxBundleBytes int64 = 200 << 20
	// maxBundleFile is the largest single file put in a bundle; larger files are left out.
	maxBundleFile int64 = 20 << 20
)

// Bundle is a source bundle and where it is stored.
type Bundle struct {
	Root     string   `json:"root"`     // bundle root (absolute; lowest common ancestor of the app's inputs)
	Includes []string `json:"includes"` // paths under Root put in the bundle (slash-separated)
	Workdir  string   `json:"workdir"`  // compose directory relative to Root ("." when it is the root)
	SHA256   string   `json:"sha256"`
	Files    int      `json:"files"`
	Bytes    int64    `json:"bytes"`
	Bucket   string   `json:"bucket,omitempty"` // set by UploadBundle
	Key      string   `json:"key"`
	Path     string   `json:"path"`               // local tar.gz (removed after the upload)
	Uploaded bool     `json:"uploaded"`           // the object is in the bucket
	Existed  bool     `json:"existed,omitempty"`  // it was already there (same content)
	Excluded []string `json:"excluded,omitempty"` // notable exclusions (large files, secrets files)
}

// composeDoc is the part of a compose file the bundle needs: build contexts and bind mounts.
type composeDoc struct {
	Services map[string]struct {
		Build   yaml.Node `yaml:"build"`
		Volumes []any     `yaml:"volumes"`
	} `yaml:"services"`
}

// BundleLayout returns the bundle root, the paths to include (relative to the root) and the compose
// working directory. composeFiles are repository-relative (primary file first, as the scanner sorts
// them). The root is the lowest common ancestor of the repository and every relative build context,
// dockerfile and bind-mount source in the compose files, so stacks that build from sibling folders
// (../service-a) are bundled with them, and only those folders.
func BundleLayout(repoDir string, composeFiles []string) (root string, includes []string, workdir string, err error) {
	repo, err := realDir(repoDir)
	if err != nil {
		return "", nil, "", err
	}
	paths := []string{repo}
	composeDir := repo
	for i, cf := range composeFiles {
		path := filepath.Join(repo, filepath.FromSlash(cf))
		if i == 0 {
			composeDir = filepath.Dir(path)
		}
		b, err := os.ReadFile(path) // #nosec G304 -- compose file of the application repository
		if err != nil {
			return "", nil, "", fmt.Errorf("compose file %s: %w", cf, err)
		}
		var doc composeDoc
		if err := yaml.Unmarshal(b, &doc); err != nil {
			return "", nil, "", fmt.Errorf("compose file %s: %w", cf, err)
		}
		base := filepath.Dir(path)
		names := make([]string, 0, len(doc.Services))
		for n := range doc.Services {
			names = append(names, n)
		}
		sort.Strings(names)
		for _, n := range names {
			svc := doc.Services[n]
			ctx, df := composeBuildNode(svc.Build)
			ctx, df = composeDefault(ctx), composeDefault(df)
			if localPath(ctx) {
				c := filepath.Join(base, ctx)
				paths = append(paths, c)
				if localPath(df) && !filepath.IsAbs(df) {
					paths = append(paths, filepath.Join(c, df))
				}
			}
			for _, extra := range composeAdditionalContexts(svc.Build) {
				if extra = composeDefault(extra); localPath(extra) {
					paths = append(paths, filepath.Join(base, extra))
				}
			}
			for _, src := range bindSources(svc.Volumes) {
				if src = composeDefault(src); localPath(src) {
					paths = append(paths, filepath.Join(base, src))
				}
			}
		}
	}
	// A path that does not exist is a default a later compose file overrides (BOS: the base file's
	// ../BOS-SalesOps-mc, replaced by the bootcamp overlay); it cannot be bundled and is not needed.
	kept := paths[:0]
	for _, p := range paths {
		if r, err := filepath.EvalSymlinks(p); err == nil {
			kept = append(kept, r)
		}
	}
	paths = kept
	root = commonAncestor(paths)
	if home, _ := os.UserHomeDir(); root == string(filepath.Separator) || (home != "" && root == filepath.Clean(home)) {
		return "", nil, "", fmt.Errorf("the compose build contexts and bind mounts reach up to %s: refusing to bundle a home or root directory (keep the stack's folders under one parent)", root)
	}
	if cd, err := filepath.EvalSymlinks(composeDir); err == nil {
		composeDir = cd
	}
	workdir, err = filepath.Rel(root, composeDir)
	if err != nil {
		return "", nil, "", err
	}
	includes = minimalIncludes(root, paths)
	return root, includes, filepath.ToSlash(workdir), nil
}

func realDir(p string) (string, error) {
	abs, err := filepath.Abs(p)
	if err != nil {
		return "", err
	}
	return filepath.EvalSymlinks(abs)
}

// localPath reports whether a compose path is a relative path on the local disk (not a URL, git
// context, named volume, variable or home-relative path).
func localPath(p string) bool {
	if p == "" || strings.Contains(p, "://") || strings.HasPrefix(p, "git@") || strings.Contains(p, "$") || strings.HasPrefix(p, "~") {
		return false
	}
	return !filepath.IsAbs(p)
}

// composeDefaultRe matches compose interpolation with a default: ${VAR:-default} or ${VAR-default}.
var composeDefaultRe = regexp.MustCompile(`\$\{[A-Za-z_][A-Za-z0-9_]*:?-([^}]*)\}`)

// composeDefault resolves ${VAR:-default} to its default, which is what compose uses when the host's
// .env does not set the variable (BOS: ${SALESOPS_DIR:-../BOS-SalesOps}/src). Paths that still contain
// a variable after this stay non-local and are not bundled.
func composeDefault(p string) string { return composeDefaultRe.ReplaceAllString(p, "$1") }

// composeAdditionalContexts returns the values of build.additional_contexts (map or list form).
func composeAdditionalContexts(n yaml.Node) []string {
	if n.Kind == yaml.AliasNode && n.Alias != nil {
		n = *n.Alias
	}
	if n.Kind != yaml.MappingNode {
		return nil
	}
	var out []string
	for i := 0; i+1 < len(n.Content); i += 2 {
		if n.Content[i].Value != "additional_contexts" {
			continue
		}
		v := n.Content[i+1]
		switch v.Kind {
		case yaml.MappingNode:
			for j := 1; j < len(v.Content); j += 2 {
				out = append(out, v.Content[j].Value)
			}
		case yaml.SequenceNode:
			for _, e := range v.Content {
				if _, val, ok := strings.Cut(e.Value, "="); ok {
					out = append(out, val)
				}
			}
		}
	}
	return out
}

func composeBuildNode(n yaml.Node) (ctx, dockerfile string) {
	if n.Kind == yaml.AliasNode && n.Alias != nil { // build: *anchor (BOS: x-salesops-build)
		n = *n.Alias
	}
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
		if ctx == "" {
			ctx = "."
		}
	}
	return ctx, dockerfile
}

// bindSources returns the relative host sources of bind mounts (short "./src:/dst[:mode]" or long
// {type: bind, source}). Named volumes and absolute host paths are not part of the bundle.
func bindSources(vols []any) []string {
	var out []string
	for _, v := range vols {
		var src string
		switch x := v.(type) {
		case string:
			parts := strings.Split(x, ":")
			if len(parts) < 2 {
				continue
			}
			src = parts[0]
		case map[string]any:
			if fmt.Sprint(x["type"]) != "bind" {
				continue
			}
			src = fmt.Sprint(x["source"])
		default:
			continue
		}
		if strings.HasPrefix(src, ".") && localPath(src) {
			out = append(out, src)
		}
	}
	return out
}

// commonAncestor returns the deepest directory containing every path.
func commonAncestor(paths []string) string {
	sep := string(filepath.Separator)
	split := func(p string) []string { return strings.Split(strings.Trim(p, sep), sep) }
	common := split(paths[0])
	for _, p := range paths[1:] {
		parts := split(p)
		n := 0
		for n < len(common) && n < len(parts) && common[n] == parts[n] {
			n++
		}
		common = common[:n]
	}
	return sep + filepath.Join(common...)
}

// minimalIncludes returns the paths relative to root, dropping those inside another included path.
func minimalIncludes(root string, paths []string) []string {
	var rels []string
	for _, p := range paths {
		r, err := filepath.Rel(root, p)
		if err != nil {
			continue
		}
		rels = append(rels, filepath.ToSlash(r))
	}
	sort.Strings(rels)
	var out []string
	for _, r := range rels {
		covered := false
		for _, o := range out {
			if o == "." || r == o || strings.HasPrefix(r, o+"/") {
				covered = true
				break
			}
		}
		if !covered {
			out = append(out, r)
		}
	}
	return out
}

// excludedDirs are never bundled: VCS data, dependencies and build output the host rebuilds.
var excludedDirs = map[string]bool{".git": true, "node_modules": true, ".venv": true, "__pycache__": true,
	".next": true, "dist": true, ".terraform": true}

// excludedFile reports whether a file is left out of the bundle, and why (empty reason: silently,
// for routine exclusions).
func excludedFile(name string, size int64) (bool, string) {
	lower := strings.ToLower(name)
	switch {
	case isSecretEnvFile(lower):
		return true, "environment file (secrets come from SSM)"
	case strings.HasSuffix(lower, ".mp4"), strings.HasSuffix(lower, ".mov"), lower == ".ds_store":
		return true, ""
	case size > maxBundleFile:
		return true, fmt.Sprintf("larger than %d MB", maxBundleFile>>20)
	}
	return false, ""
}

// isSecretEnvFile: .env, .env.local, prod.env, ... but not .env.example or .env.local.example.
func isSecretEnvFile(lower string) bool {
	if strings.HasSuffix(lower, ".example") {
		return false
	}
	return lower == ".env" || strings.HasPrefix(lower, ".env.") || strings.HasSuffix(lower, ".env")
}

// ErrBundleTooLarge is returned when the compressed bundle exceeds the limit.
var ErrBundleTooLarge = errors.New("source bundle too large")

type limitWriter struct {
	w   io.Writer
	n   int64
	max int64
}

func (l *limitWriter) Write(p []byte) (int, error) {
	l.n += int64(len(p))
	if l.max > 0 && l.n > l.max {
		return 0, fmt.Errorf("%w: more than %d MB compressed (exclude large assets, or ship them separately)", ErrBundleTooLarge, l.max>>20)
	}
	return l.w.Write(p)
}

// WriteBundle writes a deterministic tar.gz of includes (relative to root) to w: entries in lexical
// order, fixed timestamps, owner and permissions (0644, or 0755 for executables), no gzip name or
// time. Symbolic links are skipped. A workdir other than "." is recorded in WorkdirMarker. It
// returns the file count, the compressed size and notable exclusions; it fails when the compressed
// size passes maxBytes (0: MaxBundleBytes).
func WriteBundle(w io.Writer, root string, includes []string, workdir string, maxBytes int64) (files int, size int64, excluded []string, err error) {
	if maxBytes == 0 {
		maxBytes = MaxBundleBytes
	}
	lw := &limitWriter{w: w, max: maxBytes}
	gz, _ := gzip.NewWriterLevel(lw, gzip.BestCompression)
	tw := tar.NewWriter(gz)
	epoch := time.Unix(0, 0).UTC()
	seenDir := map[string]bool{}
	addDir := func(rel string) error {
		if rel == "." || seenDir[rel] {
			return nil
		}
		seenDir[rel] = true
		return tw.WriteHeader(&tar.Header{Typeflag: tar.TypeDir, Name: rel + "/", Mode: 0o755, ModTime: epoch, Format: tar.FormatPAX})
	}
	// parents of an include (e.g. "svc" for "svc/config/app.yml") are written as directories first.
	addParents := func(rel string) error {
		parts := strings.Split(rel, "/")
		for i := 1; i < len(parts); i++ {
			if err := addDir(strings.Join(parts[:i], "/")); err != nil {
				return err
			}
		}
		return nil
	}
	if workdir != "" && workdir != "." {
		marker := []byte(workdir + "\n")
		if err := tw.WriteHeader(&tar.Header{Typeflag: tar.TypeReg, Name: WorkdirMarker, Size: int64(len(marker)), Mode: 0o644, ModTime: epoch, Format: tar.FormatPAX}); err != nil {
			return 0, 0, nil, err
		}
		if _, err := tw.Write(marker); err != nil {
			return 0, 0, nil, err
		}
	}
	for _, inc := range includes {
		start := filepath.Join(root, filepath.FromSlash(inc))
		if _, statErr := os.Lstat(start); statErr != nil {
			return files, lw.n, excluded, fmt.Errorf("bundle input %s: %w", inc, statErr)
		}
		if inc != "." {
			if err := addParents(inc); err != nil {
				return files, lw.n, excluded, err
			}
		}
		err = filepath.WalkDir(start, func(path string, d fs.DirEntry, err error) error {
			if err != nil {
				return err
			}
			rel, _ := filepath.Rel(root, path)
			rel = filepath.ToSlash(rel)
			if d.IsDir() {
				if excludedDirs[d.Name()] && path != start {
					return filepath.SkipDir
				}
				return addDir(rel)
			}
			if !d.Type().IsRegular() {
				return nil // symbolic links, sockets, devices
			}
			info, err := d.Info()
			if err != nil {
				return err
			}
			if skip, why := excludedFile(d.Name(), info.Size()); skip {
				if why != "" {
					excluded = append(excluded, rel+" ("+why+")")
				}
				return nil
			}
			mode := int64(0o644)
			if info.Mode()&0o111 != 0 {
				mode = 0o755
			}
			if err := tw.WriteHeader(&tar.Header{Typeflag: tar.TypeReg, Name: rel, Size: info.Size(), Mode: mode, ModTime: epoch, Format: tar.FormatPAX}); err != nil {
				return err
			}
			f, err := os.Open(path) // #nosec G304 G122 -- regular file (not a symlink) under the bundle root
			if err != nil {
				return err
			}
			defer f.Close()
			if _, err := io.CopyN(tw, f, info.Size()); err != nil {
				return err
			}
			files++
			return nil
		})
		if err != nil {
			return files, lw.n, excluded, err
		}
	}
	if err := tw.Close(); err != nil {
		return files, lw.n, excluded, err
	}
	if err := gz.Close(); err != nil {
		return files, lw.n, excluded, err
	}
	return files, lw.n, excluded, nil
}
