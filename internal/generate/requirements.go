package generate

import (
	"errors"
	"fmt"
	"math/big"
	"os"
	"path"
	"path/filepath"
	"sort"
	"strings"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
	"github.com/zclconf/go-cty/cty"
	"gopkg.in/yaml.v3"
)

// Deployment requirements (deployments/<app>/requirements.yaml) are module inputs an engineer reviewed
// and added to a deployment by hand, for example autoscaling or a spend alarm. Every main.tf that
// infra-pilot installs for that deployment (generate, --regenerate, AI remediation) must keep them:
//   - RequirementsTask lists them in the generation task, so the AI writes them on the first attempt;
//   - GuardRequirements rejects main.tf that drops one (the AI repairs it, as for the other guards).
//
// The file is deliberately separate from deploy.yaml: editing deploy.yaml makes the next deploy
// regenerate Terraform with the AI, while adding or changing a requirement changes nothing until the
// next generation.

// RequirementsFile is the file name inside deployments/<app>/.
const RequirementsFile = "requirements.yaml"

// Requirements is the parsed requirements file.
type Requirements struct {
	Modules []ModuleRequirement `yaml:"modules"`
}

// ModuleRequirement requires that module <Module> (label in main.tf) from library module <Source> sets every
// input in Values to exactly that literal (null included) and every input in Present to something.
// Inputs inside an object are addressed with dots: "bedrock_spend.usd_per_hour_threshold".
type ModuleRequirement struct {
	Module  string         `yaml:"module"`
	Source  string         `yaml:"source"`
	Reason  string         `yaml:"reason"`
	Values  map[string]any `yaml:"values"`
	Present []string       `yaml:"present"`
}

// LoadRequirements reads deployDir/requirements.yaml; a missing file means no requirements.
func LoadRequirements(deployDir string) (*Requirements, error) {
	b, err := os.ReadFile(filepath.Join(deployDir, RequirementsFile)) // #nosec G304 -- file in the deployment directory of the repository
	if errors.Is(err, os.ErrNotExist) {
		return &Requirements{}, nil
	}
	if err != nil {
		return nil, err
	}
	var r Requirements
	if err := yaml.Unmarshal(b, &r); err != nil {
		return nil, fmt.Errorf("%s: %w", RequirementsFile, err)
	}
	for i, m := range r.Modules {
		if m.Module == "" || m.Source == "" || (len(m.Values) == 0 && len(m.Present) == 0) {
			return nil, fmt.Errorf("%s: modules[%d] needs module, source and at least one of values or present", RequirementsFile, i)
		}
	}
	return &r, nil
}

// RequirementsTask is the generation-task section for the requirements ("" when there are none).
func RequirementsTask(r *Requirements) string {
	if r == nil || len(r.Modules) == 0 {
		return ""
	}
	var b strings.Builder
	b.WriteString("\n## Deployment requirements (" + RequirementsFile + ", reviewed by the engineer)\n")
	b.WriteString("Keep these module inputs exactly; main.tf that drops or changes one is rejected. Dotted names are attributes of an object input.\n")
	for _, m := range r.Modules {
		fmt.Fprintf(&b, "- module %q (library %s)", m.Module, m.Source)
		if m.Reason != "" {
			b.WriteString(": " + m.Reason)
		}
		b.WriteString("\n")
		for _, k := range sortedKeys(m.Values) {
			fmt.Fprintf(&b, "  - %s = %s\n", k, hclLiteral(m.Values[k]))
		}
		for _, k := range m.Present {
			fmt.Fprintf(&b, "  - %s must be set\n", k)
		}
	}
	return b.String()
}

// GuardRequirements returns one problem per requirement main.tf does not meet.
func GuardRequirements(src []byte, r *Requirements) []string {
	if r == nil || len(r.Modules) == 0 {
		return nil
	}
	body, _ := parse(src, "main.tf")
	if body == nil {
		return nil // GuardMain reports the parse error
	}
	modules := map[string]*hclsyntax.Block{}
	for _, b := range body.Blocks {
		if b.Type == "module" && len(b.Labels) == 1 {
			modules[b.Labels[0]] = b
		}
	}
	var errs []string
	for _, m := range r.Modules {
		b, ok := modules[m.Module]
		if !ok {
			errs = append(errs, fmt.Sprintf("main.tf: module %q (library %s) is required by %s (%s)", m.Module, m.Source, RequirementsFile, m.Reason))
			continue
		}
		if s, _ := literal(b, "source"); path.Base(s) != m.Source {
			errs = append(errs, fmt.Sprintf("main.tf line %d: module %q must use library module %s (%s)", b.DefRange().Start.Line, m.Module, m.Source, RequirementsFile))
			continue
		}
		fail := func(f string, a ...any) {
			errs = append(errs, fmt.Sprintf("main.tf line %d: module %q: %s (required by %s: %s)", b.DefRange().Start.Line, m.Module, fmt.Sprintf(f, a...), RequirementsFile, m.Reason))
		}
		for _, k := range sortedKeys(m.Values) {
			e := findInput(b, k)
			if e == nil {
				fail("set %s = %s", k, hclLiteral(m.Values[k]))
				continue
			}
			v, diags := e.Value(nil)
			if diags.HasErrors() || !equalLiteral(v, m.Values[k]) {
				fail("%s must be the literal %s", k, hclLiteral(m.Values[k]))
			}
		}
		for _, k := range m.Present {
			if findInput(b, k) == nil {
				fail("set %s", k)
			}
		}
	}
	return errs
}

// findInput returns the expression of input "a" or "a.b.c" (attributes of object constructors).
func findInput(b *hclsyntax.Block, name string) hclsyntax.Expression {
	parts := strings.Split(name, ".")
	a, ok := b.Body.Attributes[parts[0]]
	if !ok {
		return nil
	}
	e := a.Expr
	for _, p := range parts[1:] {
		obj, ok := e.(*hclsyntax.ObjectConsExpr)
		if !ok {
			return nil
		}
		e = nil
		for _, it := range obj.Items {
			if objectKey(it.KeyExpr) == p {
				e = it.ValueExpr
				break
			}
		}
		if e == nil {
			return nil
		}
	}
	return e
}

func objectKey(k hclsyntax.Expression) string {
	if ok, isKey := k.(*hclsyntax.ObjectConsKeyExpr); isKey {
		if name := hcl.ExprAsKeyword(ok.Wrapped); name != "" {
			return name
		}
		k = ok.Wrapped
	}
	v, diags := k.Value(nil)
	if diags.HasErrors() || !v.IsKnown() || v.IsNull() || !v.Type().Equals(cty.String) {
		return ""
	}
	return v.AsString()
}

func equalLiteral(v cty.Value, want any) bool {
	if !v.IsKnown() {
		return false
	}
	if want == nil {
		return v.IsNull()
	}
	if v.IsNull() {
		return false
	}
	switch w := want.(type) {
	case bool:
		return v.Type().Equals(cty.Bool) && v.True() == w
	case string:
		return v.Type().Equals(cty.String) && v.AsString() == w
	case int:
		return v.Type().Equals(cty.Number) && v.AsBigFloat().Cmp(new(big.Float).SetInt64(int64(w))) == 0
	case float64:
		f, _ := v.AsBigFloat().Float64()
		return v.Type().Equals(cty.Number) && f == w
	}
	return false
}

func hclLiteral(v any) string {
	switch w := v.(type) {
	case nil:
		return "null"
	case string:
		return fmt.Sprintf("%q", w)
	}
	return fmt.Sprint(v)
}

func sortedKeys(m map[string]any) []string {
	keys := make([]string, 0, len(m))
	for k := range m {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	return keys
}
