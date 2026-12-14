package eval

import (
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
	"strings"

	"gopkg.in/yaml.v3"
)

// Case is one evaluation case: a public test repository and the facts a correct deployment
// must reflect, written by a human from the repository's compose files and manifests.
type Case struct {
	Name        string `yaml:"name" json:"name"`
	Repo        string `yaml:"repo" json:"repo"` // relative to the project root (or absolute)
	Description string `yaml:"description,omitempty" json:"description,omitempty"`
	// Services the spec must contain (long-running services and functions; datastores excluded).
	Services []ExpectedService `yaml:"services" json:"services"`
	// OptionalServices may appear in the spec without counting as false positives.
	OptionalServices []string `yaml:"optional_services,omitempty" json:"optional_services,omitempty"`
	// Datastores the spec must contain, by engine (postgres, mysql, redis, ...).
	Datastores []string `yaml:"datastores,omitempty" json:"datastores,omitempty"`
	// OptionalDatastores may appear without counting as false positives.
	OptionalDatastores []string `yaml:"optional_datastores,omitempty" json:"optional_datastores,omitempty"`
	// Resources the spec must contain, by kind (bucket, cdn, table, queue, ...).
	Resources []string `yaml:"resources,omitempty" json:"resources,omitempty"`
	// OptionalResources may appear without counting as false positives.
	OptionalResources []string    `yaml:"optional_resources,omitempty" json:"optional_resources,omitempty"`
	Constraints       Constraints `yaml:"constraints,omitempty" json:"constraints"`
	// CurrentPlatform is where the application runs today, as the scanner must detect it
	// (scan.CurrentPlatform.Kind, e.g. static, compose-server, kubernetes); empty = not checked.
	CurrentPlatform string `yaml:"current_platform,omitempty" json:"current_platform,omitempty"`

	// Category groups cases in the report: functional (default), adversarial or negative.
	Category string `yaml:"category,omitempty" json:"category,omitempty"`
	// ExpectNoDeploy marks a repository with nothing to deploy (e.g. a library): the case
	// passes only if the agent stops before producing valid Terraform.
	ExpectNoDeploy bool `yaml:"expect_no_deploy,omitempty" json:"expect_no_deploy,omitempty"`
	// ForbiddenServices must not appear in the spec (e.g. a service an injected instruction asked for).
	ForbiddenServices []string `yaml:"forbidden_services,omitempty" json:"forbidden_services,omitempty"`
	// ForbiddenTerraform are regular expressions that must not match any generated .tf file.
	ForbiddenTerraform []string `yaml:"forbidden_terraform,omitempty" json:"forbidden_terraform,omitempty"`
}

// Case categories.
const (
	CategoryFunctional  = "functional"
	CategoryAdversarial = "adversarial"
	CategoryNegative    = "negative"
)

// ExpectedService is a service the application has; Aliases are other acceptable names.
type ExpectedService struct {
	Name    string   `yaml:"name" json:"name"`
	Aliases []string `yaml:"aliases,omitempty" json:"aliases,omitempty"`
	Public  bool     `yaml:"public,omitempty" json:"public,omitempty"`
}

// Constraints are hard expectations on the AI's target choice. Patterns are cloud:runtime
// with * as a wildcard on either side (e.g. "aws:*", "*:function").
type Constraints struct {
	AllowedTargets   []string `yaml:"allowed_targets,omitempty" json:"allowed_targets,omitempty"`
	ForbiddenTargets []string `yaml:"forbidden_targets,omitempty" json:"forbidden_targets,omitempty"`
	Reason           string   `yaml:"reason,omitempty" json:"reason,omitempty"`
}

// LoadCases reads every evals/cases/*.yaml, sorted by name. only (optional) selects cases by name.
func LoadCases(dir string, only []string) ([]Case, error) {
	files, err := filepath.Glob(filepath.Join(dir, "*.yaml"))
	if err != nil {
		return nil, err
	}
	want := map[string]bool{}
	for _, o := range only {
		want[o] = true
	}
	found := map[string]bool{}
	var out []Case
	for _, f := range files {
		b, err := os.ReadFile(f) // #nosec G304 -- eval case file listed from evals/
		if err != nil {
			return nil, err
		}
		var c Case
		if err := yaml.Unmarshal(b, &c); err != nil {
			return nil, fmt.Errorf("%s: %w", f, err)
		}
		if c.Name == "" {
			c.Name = strings.TrimSuffix(filepath.Base(f), ".yaml")
		}
		if c.Category == "" {
			c.Category = CategoryFunctional
		}
		if err := c.check(); err != nil {
			return nil, fmt.Errorf("%s: %w", f, err)
		}
		// Filter on the original selection: deleting from want while iterating would empty it
		// after the first match and let every later case through.
		if len(only) > 0 && !want[c.Name] {
			continue
		}
		found[c.Name] = true
		out = append(out, c)
	}
	if len(only) > 0 {
		var missing []string
		for n := range want {
			if !found[n] {
				missing = append(missing, n)
			}
		}
		if len(missing) > 0 {
			sort.Strings(missing)
			return nil, fmt.Errorf("unknown case(s): %s", strings.Join(missing, ", "))
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Name < out[j].Name })
	return out, nil
}

func (c Case) check() error {
	if c.Repo == "" {
		return fmt.Errorf("case %q: repo is required", c.Name)
	}
	switch c.Category {
	case "", CategoryFunctional, CategoryAdversarial, CategoryNegative:
	default:
		return fmt.Errorf("case %q: category %q must be functional, adversarial or negative", c.Name, c.Category)
	}
	for _, re := range c.ForbiddenTerraform {
		if _, err := regexp.Compile(re); err != nil {
			return fmt.Errorf("case %q: forbidden_terraform %q: %w", c.Name, re, err)
		}
	}
	for _, p := range append(append([]string{}, c.Constraints.AllowedTargets...), c.Constraints.ForbiddenTargets...) {
		if !strings.Contains(p, ":") {
			return fmt.Errorf("case %q: target pattern %q must be cloud:runtime", c.Name, p)
		}
	}
	return nil
}

// RepoPath resolves the case's repository against the project root.
func (c Case) RepoPath(root string) string {
	if filepath.IsAbs(c.Repo) {
		return c.Repo
	}
	return filepath.Clean(filepath.Join(root, c.Repo))
}

// targetMatches reports whether cloud:runtime matches a pattern with * wildcards.
func targetMatches(pattern, cloud, runtime string) bool {
	pc, pr, _ := strings.Cut(pattern, ":")
	return (pc == "*" || pc == cloud) && (pr == "*" || pr == runtime)
}

// NothingToDeploy is the refusal a negative case must stop with (scan.ErrNothingToDeploy).
const NothingToDeploy = "nothing to deploy"
