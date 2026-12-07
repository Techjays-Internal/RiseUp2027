package build

// Static sites (runtime static, AWS): after apply, the site's source folder is synced to its bucket
// (from the `static_sites` Terraform output) and the CloudFront cache is invalidated when the output
// gives the distribution ID.

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

// StaticSite is one entry of the `static_sites` output.
type StaticSite struct {
	Service        string `json:"-"`
	Bucket         string `json:"bucket"`
	Source         string `json:"source"`                    // repository-relative folder of ready-to-serve files
	DistributionID string `json:"distribution_id,omitempty"` // CloudFront distribution to invalidate
}

// StaticSites parses the `static_sites` output value ({"<service>": {bucket, source[, distribution_id]}}),
// sorted by service.
func StaticSites(raw json.RawMessage) ([]StaticSite, error) {
	if len(raw) == 0 || string(raw) == "null" {
		return nil, nil
	}
	m := map[string]StaticSite{}
	if err := json.Unmarshal(raw, &m); err != nil {
		return nil, fmt.Errorf("static_sites output: %w", err)
	}
	var out []StaticSite
	for svc, s := range m {
		s.Service = svc
		out = append(out, s)
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Service < out[j].Service })
	return out, nil
}

// staticExcludes keep VCS data and environment files (secrets) out of a public site.
var staticExcludes = []string{".git/*", "*/.git/*", ".env*", "*/.env*"}

// SyncStatic uploads a site's files (aws s3 sync --delete) and invalidates its distribution.
func (b *Builder) SyncStatic(ctx context.Context, site StaticSite) error {
	if site.Bucket == "" || site.Source == "" {
		return fmt.Errorf("static site %s: the static_sites output needs bucket and source", site.Service)
	}
	src, err := repoDir(b.RepoDir, site.Source)
	if err != nil {
		return fmt.Errorf("static site %s: %w", site.Service, err)
	}
	args := []string{"s3", "sync", src, "s3://" + site.Bucket + "/", "--delete", "--only-show-errors"}
	for _, x := range staticExcludes {
		args = append(args, "--exclude", x)
	}
	args = append(args, "--region", b.Cfg.Targets.AWS.Region)
	if _, err := b.run(ctx, execx.Cmd{Name: "aws", Args: args, Env: config.AWSCLIRetryEnv(b.Env), Timeout: 20 * time.Minute, Log: b.Log}); err != nil {
		return fmt.Errorf("static site %s: upload: %w", site.Service, err)
	}
	if site.DistributionID == "" {
		return nil
	}
	if _, err := b.aws(ctx, "cloudfront", "create-invalidation", "--distribution-id", site.DistributionID, "--paths", "/*"); err != nil {
		return fmt.Errorf("static site %s: invalidate the CDN cache: %w", site.Service, err)
	}
	return nil
}

// repoDir resolves a repository-relative directory that must stay inside the repository.
func repoDir(root, rel string) (string, error) {
	realRoot, err := filepath.EvalSymlinks(root)
	if err != nil {
		return "", err
	}
	real, err := filepath.EvalSymlinks(filepath.Join(root, rel))
	if err != nil {
		return "", err
	}
	r, err := filepath.Rel(realRoot, real)
	if err != nil || r == ".." || filepath.IsAbs(r) || (len(r) > 2 && r[:3] == ".."+string(filepath.Separator)) {
		return "", fmt.Errorf("%s resolves outside the repository", rel)
	}
	if st, err := os.Stat(real); err != nil || !st.IsDir() {
		return "", fmt.Errorf("%s is not a directory", rel)
	}
	return real, nil
}
