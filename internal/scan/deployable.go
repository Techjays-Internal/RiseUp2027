package scan

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"strings"
)

// ErrNothingToDeploy is returned when a repository has nothing that runs: no application or
// proxy service, no function and no static web content. The agent stops there instead of
// inventing a service (eval case library-only).
var ErrNothingToDeploy = errors.New("nothing to deploy")

// staticRoots are the folders, relative to the repository root, where static web content counts
// as deployable (a site served by nginx or a bucket behind a CDN).
var staticRoots = []string{".", "public", "site", "www", "static", "html"}

// CheckDeployable returns nil when the profile of the repository at root has something to
// deploy, and an error wrapping ErrNothingToDeploy (with the reasons) otherwise. It is
// deterministic: the decision does not depend on the AI.
func CheckDeployable(root string, p *Profile) error {
	for _, s := range p.Services {
		if s.Kind == "app" || s.Kind == "proxy" {
			return nil
		}
	}
	if len(p.Functions) > 0 {
		return nil
	}
	for _, d := range staticRoots {
		if _, err := os.Stat(filepath.Join(root, d, "index.html")); err == nil {
			return nil
		}
	}
	reasons := []string{"no application service, function or static site (index.html) was found"}
	for _, w := range p.Warnings {
		if strings.Contains(w, "looks like a library") {
			reasons = append(reasons, w)
		}
	}
	if len(p.Services) > 0 {
		reasons = append(reasons, fmt.Sprintf("only datastores were found (%d)", len(p.Services)))
	}
	return fmt.Errorf("%w: %s", ErrNothingToDeploy, strings.Join(reasons, "; "))
}
