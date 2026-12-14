package registry

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
	"time"

	tfjson "github.com/hashicorp/terraform-json"
	"github.com/zclconf/go-cty/cty"

	"infra-pilot/internal/execx"
)

// Schemas holds provider resource schemas from `terraform providers schema -json`.
type Schemas struct{ ps *tfjson.ProviderSchemas }

// ParseSchemas parses `terraform providers schema -json` output.
func ParseSchemas(b []byte) (*Schemas, error) {
	var ps tfjson.ProviderSchemas
	if err := ps.UnmarshalJSON(b); err != nil {
		return nil, fmt.Errorf("parse provider schemas: %w", err)
	}
	return &Schemas{ps: &ps}, nil
}

// LoadSchemas extracts provider schemas from an initialised Terraform directory, caching the
// JSON next to the lock file hash so repeated calls are cheap. bin is terraform or tofu.
func LoadSchemas(ctx context.Context, bin, dir string, env []string, cacheDir string) (*Schemas, error) {
	key := ""
	if lock, err := os.ReadFile(filepath.Join(dir, ".terraform.lock.hcl")); err == nil && cacheDir != "" { // #nosec G304 -- lock file of the deployment root being validated
		sum := sha256.Sum256(lock)
		key = filepath.Join(cacheDir, "provider-schemas", hex.EncodeToString(sum[:8])+".json")
		if b, err := os.ReadFile(key); err == nil { // #nosec G304 G703 -- key is cacheDir + a hex hash
			return ParseSchemas(b)
		}
	}
	res, err := execx.Run(ctx, execx.Cmd{Name: bin, Args: []string{"providers", "schema", "-json"}, Dir: dir, Env: env, Timeout: 5 * time.Minute})
	if err != nil {
		return nil, err
	}
	if key != "" && os.MkdirAll(filepath.Dir(key), 0o700) == nil { // #nosec G703 -- key is cacheDir + a hex hash
		_ = os.WriteFile(key, []byte(res.Stdout), 0o600) // #nosec G703 -- key is cacheDir + a hex hash
	}
	return ParseSchemas([]byte(res.Stdout))
}

// ResourceTypes returns every managed resource type the providers support.
func (s *Schemas) ResourceTypes() map[string]bool {
	out := map[string]bool{}
	for _, p := range s.ps.Schemas {
		for t := range p.ResourceSchemas {
			out[t] = true
		}
	}
	return out
}

func (s *Schemas) resource(t string) *tfjson.Schema {
	for _, p := range s.ps.Schemas {
		if r, ok := p.ResourceSchemas[t]; ok {
			return r
		}
	}
	return nil
}

// Describe renders ONLY the requested resource types (attributes and one level of
// nested blocks), so the prompt carries the exact current schema and nothing else.
// Unknown types are reported so the agent can choose another approach.
func (s *Schemas) Describe(types []string) (string, []string) {
	var b strings.Builder
	var unknown []string
	seen := map[string]bool{}
	for _, t := range types {
		t = strings.TrimSpace(t)
		if t == "" || seen[t] {
			continue
		}
		seen[t] = true
		r := s.resource(t)
		if r == nil || r.Block == nil {
			unknown = append(unknown, t)
			continue
		}
		fmt.Fprintf(&b, "## Resource %s (provider schema version %d)\n", t, r.Version)
		writeBlock(&b, r.Block, "")
		b.WriteString("\n")
	}
	return b.String(), unknown
}

func writeBlock(b *strings.Builder, blk *tfjson.SchemaBlock, indent string) {
	names := make([]string, 0, len(blk.Attributes))
	for n := range blk.Attributes {
		names = append(names, n)
	}
	sort.Strings(names)
	for _, n := range names {
		a := blk.Attributes[n]
		if a.Computed && !a.Optional && !a.Required {
			continue // read-only attributes are not settable
		}
		mode := "optional"
		if a.Required {
			mode = "REQUIRED"
		}
		typ := "nested attributes"
		if a.AttributeType != cty.NilType {
			typ = a.AttributeType.FriendlyName()
		}
		extra := ""
		if a.Sensitive {
			extra += " sensitive"
		}
		if a.Deprecated {
			extra += " DEPRECATED"
		}
		fmt.Fprintf(b, "%s- `%s` %s (%s%s)\n", indent, n, typ, mode, extra)
	}
	blocks := make([]string, 0, len(blk.NestedBlocks))
	for n := range blk.NestedBlocks {
		blocks = append(blocks, n)
	}
	sort.Strings(blocks)
	for _, n := range blocks {
		nb := blk.NestedBlocks[n]
		fmt.Fprintf(b, "%s- block `%s` (%s, min %d, max %d)\n", indent, n, nb.NestingMode, nb.MinItems, nb.MaxItems)
		if indent == "" && nb.Block != nil {
			writeBlock(b, nb.Block, indent+"  ")
		}
	}
}
