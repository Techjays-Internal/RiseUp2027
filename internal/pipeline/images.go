package pipeline

import (
	"context"
	"encoding/json"
	"os"
	"strings"
)

// imageRefs reads an images.tfvars.json file ({"images": {"<service>": "<image ref>"}}).
func imageRefs(varFile string) (map[string]string, error) {
	b, err := os.ReadFile(varFile) // #nosec G304 -- images.tfvars.json of a run directory
	if err != nil {
		return nil, err
	}
	var v struct {
		Images map[string]string `json:"images"`
	}
	if err := json.Unmarshal(b, &v); err != nil {
		return nil, err
	}
	return v.Images, nil
}

// ecrRepoTag splits an ECR image reference ("<acct>.dkr.ecr.<region>.amazonaws.com/<repo>:<tag>")
// into repository and tag. ok is false for images that are not in ECR.
func ecrRepoTag(ref string) (repo, tag string, ok bool) {
	host, rest, found := strings.Cut(ref, "/")
	if !found || !strings.Contains(host, ".dkr.ecr.") {
		return "", "", false
	}
	i := strings.LastIndex(rest, ":")
	if i <= 0 || strings.Contains(rest[i:], "/") {
		return "", "", false
	}
	return rest[:i], rest[i+1:], true
}

// ecrImageExists reports whether repo:tag is in ECR (a variable for tests).
var ecrImageExists = func(ctx context.Context, p *P, repo, tag string) bool {
	return p.awsCLI(ctx, nil, "ecr", "describe-images", "--repository-name", repo, "--image-ids", "imageTag="+tag) == nil
}

// imagesStillPushed reports whether every ECR image a previous run built is still in the
// registry, so the build can be skipped. A destroy deletes the app's ECR repositories, so an
// unchanged repository is not enough: reusing the old references then fails at deploy time
// with CannotPullContainerError (seen on real AWS, 2026-12-05). Off real AWS it trusts the file.
func (p *P) imagesStillPushed(ctx context.Context, varFile string) bool {
	refs, err := imageRefs(varFile)
	if err != nil {
		return false
	}
	if !p.realAWS() {
		return true
	}
	for _, ref := range refs {
		repo, tag, ok := ecrRepoTag(ref)
		if !ok {
			continue // public or non-ECR image: nothing infra-pilot pushed
		}
		if !ecrImageExists(ctx, p, repo, tag) {
			return false
		}
	}
	return true
}
