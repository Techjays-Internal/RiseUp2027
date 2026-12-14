package gates

// Plan-verified false positives for split S3 resources.
//
// Trivy's plan scan does not link aws_s3_bucket_public_access_block and
// aws_s3_bucket_server_side_encryption_configuration to the bucket they configure, so it reports the
// public-access-block checks (AWS-0086/0087/0091/0093) and the customer-managed-key check (AWS-0132)
// on every bucket built from separate resources (modules/aws/s3-bucket). This filter re-checks those
// five IDs, and only those, against the plan itself: a finding is marked verified only when the plan
// holds a linked resource in the same module instance with every required setting. Missing or partial
// evidence leaves the finding exactly as Trivy reported it.

import (
	"crypto/md5" // #nosec G501 -- reproduces Trivy's resource naming, not a security use
	"encoding/hex"
	"encoding/json"
	"fmt"
	"sort"
	"strings"
)

// VerifiedSource is the source recorded for findings this filter clears.
const VerifiedSource = "verified-false-positive"

var publicAccessBlockIDs = map[string]bool{"AWS-0086": true, "AWS-0087": true, "AWS-0091": true, "AWS-0093": true}

const cmkEncryptionID = "AWS-0132"

var publicAccessSettings = []string{"block_public_acls", "block_public_policy", "ignore_public_acls", "restrict_public_buckets"}

type planResource struct {
	Address       string          `json:"address"`
	ModuleAddress string          `json:"module_address"`
	Mode          string          `json:"mode"`
	Type          string          `json:"type"`
	Name          string          `json:"name"`
	Index         json.RawMessage `json:"index"`
	Change        struct {
		After        map[string]any `json:"after"`
		AfterUnknown map[string]any `json:"after_unknown"`
	} `json:"change"`
}

type cfgResource struct {
	Type        string                     `json:"type"`
	Name        string                     `json:"name"`
	Mode        string                     `json:"mode"`
	Expressions map[string]json.RawMessage `json:"expressions"`
}

type cfgModule struct {
	Resources   []cfgResource      `json:"resources"`
	ModuleCalls map[string]cfgCall `json:"module_calls"`
}

type cfgCall struct {
	Source      string                     `json:"source"`
	Expressions map[string]json.RawMessage `json:"expressions"`
	Module      cfgModule                  `json:"module"`
}

type planDoc struct {
	ResourceChanges []planResource `json:"resource_changes"`
	Configuration   struct {
		RootModule *cfgModule `json:"root_module"`
	} `json:"configuration"`
}

// verifyPlanFalsePositives marks Trivy findings in the five split-S3 IDs as verified false positives
// when the plan proves the setting. Every other finding, and any finding without full evidence, is
// returned unchanged. An unreadable plan changes nothing.
func verifyPlanFalsePositives(fs []Finding, planJSON []byte) []Finding {
	var plan planDoc
	if len(planJSON) == 0 || json.Unmarshal(planJSON, &plan) != nil {
		return fs
	}
	for i := range fs {
		f := &fs[i]
		if f.Tool != "trivy" || !(publicAccessBlockIDs[f.ID] || f.ID == cmkEncryptionID) {
			continue
		}
		if reason := plan.verify(f.ID, f.Resource); reason != "" {
			f.Verified, f.Blocking = reason, false
		}
	}
	return fs
}

// verify returns the reason the finding is a false positive, or "" when the plan does not prove it.
// Every bucket instance the Trivy resource name can refer to must carry the evidence.
func (p *planDoc) verify(id, resource string) string {
	buckets := p.bucketsFor(resource)
	if len(buckets) == 0 {
		return ""
	}
	var reasons []string
	for _, b := range buckets {
		var r string
		if id == cmkEncryptionID {
			r = p.verifyEncryption(b)
		} else {
			r = p.verifyPublicAccessBlock(b)
		}
		if r == "" {
			return ""
		}
		reasons = append(reasons, r)
	}
	return "verified false positive: " + strings.Join(reasons, "; ")
}

// bucketsFor maps a Trivy resource name to the planned aws_s3_bucket instances it can mean. Trivy names
// resources in modules "<type>.<name>_<md5(module address)>" (trivyResourceName); the full plan address
// is accepted too.
func (p *planDoc) bucketsFor(resource string) []planResource {
	var out []planResource
	for _, r := range p.ResourceChanges {
		if r.Mode != "managed" || r.Type != "aws_s3_bucket" || r.Change.After == nil {
			continue
		}
		if resource == r.Address || resource == r.Type+"."+trivyResourceName(r.Address, r.Type, r.Name) {
			out = append(out, r)
		}
	}
	return out
}

// trivyResourceName reproduces Trivy's moduleResourceName (pkg/iac/scanners/terraformplan/tfjson/parser),
// including its trimming of a ".data" suffix from the module address.
func trivyResourceName(address, typ, name string) string {
	if !strings.HasPrefix(address, "module.") {
		return name
	}
	parts := strings.Split(address, "."+typ+".")
	sum := md5.Sum([]byte(strings.TrimSuffix(parts[0], ".data"))) // #nosec G401
	return name + "_" + hex.EncodeToString(sum[:])
}

func (p *planDoc) verifyPublicAccessBlock(bucket planResource) string {
	for _, blk := range p.linked(bucket, "aws_s3_bucket_public_access_block") {
		ok := true
		for _, s := range publicAccessSettings {
			if v, isBool := blk.res.Change.After[s].(bool); !isBool || !v {
				ok = false
				break
			}
		}
		if ok {
			return fmt.Sprintf("%s (linked by %s) has %s = true in the plan", blk.res.Address, blk.how, strings.Join(publicAccessSettings, ", "))
		}
	}
	return ""
}

func (p *planDoc) verifyEncryption(bucket planResource) string {
	for _, enc := range p.linked(bucket, "aws_s3_bucket_server_side_encryption_configuration") {
		if key := p.kmsEvidence(enc.res); key != "" {
			return fmt.Sprintf("%s (linked by %s) applies sse_algorithm = aws:kms with kms_master_key_id %s", enc.res.Address, enc.how, key)
		}
	}
	return ""
}

// kmsEvidence returns how the customer-managed key is known, or "" without one. The rule must set
// sse_algorithm "aws:kms" (a known value) and a kms_master_key_id that is a known non-empty value, or is
// unknown until apply and configured from a KMS key resource or a KMS module output.
func (p *planDoc) kmsEvidence(enc planResource) string {
	rules, _ := enc.Change.After["rule"].([]any)
	unknownRules, _ := enc.Change.AfterUnknown["rule"].([]any)
	for i, r := range rules {
		rule, _ := r.(map[string]any)
		defs, _ := rule["apply_server_side_encryption_by_default"].([]any)
		for j, d := range defs {
			def, _ := d.(map[string]any)
			if alg, _ := def["sse_algorithm"].(string); alg != "aws:kms" {
				continue
			}
			if key, _ := def["kms_master_key_id"].(string); key != "" {
				return "set in the plan"
			}
			if !afterUnknown(unknownRules, i, j) {
				continue
			}
			if ref := p.kmsKeyReference(enc); ref != "" {
				return "known after apply, configured from " + ref
			}
		}
	}
	return ""
}

func afterUnknown(rules []any, i, j int) bool {
	if i >= len(rules) {
		return false
	}
	rule, _ := rules[i].(map[string]any)
	defs, _ := rule["apply_server_side_encryption_by_default"].([]any)
	if j >= len(defs) {
		return false
	}
	def, _ := defs[j].(map[string]any)
	v, _ := def["kms_master_key_id"].(bool)
	return v
}

// kmsKeyReference follows the configuration expression of kms_master_key_id (through module
// variables, up to the root) to a KMS key resource or a KMS module output.
func (p *planDoc) kmsKeyReference(enc planResource) string {
	path, ok := modulePath(enc.ModuleAddress)
	if !ok {
		return ""
	}
	cr := p.cfgResource(path, enc.Type, enc.Name)
	if cr == nil {
		return ""
	}
	var refs []string
	var rules []map[string]json.RawMessage
	_ = json.Unmarshal(cr.Expressions["rule"], &rules)
	for _, rule := range rules {
		var defs []map[string]json.RawMessage
		_ = json.Unmarshal(rule["apply_server_side_encryption_by_default"], &defs)
		for _, d := range defs {
			refs = append(refs, references(d["kms_master_key_id"])...)
		}
	}
	return p.resolveKMS(refs, path, 0)
}

func (p *planDoc) resolveKMS(refs []string, path []string, depth int) string {
	if depth > 10 {
		return ""
	}
	mod := p.cfgModule(path)
	for _, ref := range refs {
		for _, prefix := range []string{"aws_kms_key.", "aws_kms_alias.", "data.aws_kms_key.", "data.aws_kms_alias."} {
			if strings.HasPrefix(ref, prefix) {
				return ref
			}
		}
		if rest, ok := strings.CutPrefix(ref, "module."); ok && mod != nil {
			name, _, _ := strings.Cut(rest, ".")
			name, _, _ = strings.Cut(name, "[")
			if call, ok := mod.ModuleCalls[name]; ok && (strings.Contains(strings.ToLower(name), "kms") || strings.Contains(strings.ToLower(call.Source), "kms")) {
				return ref
			}
		}
		if v, ok := strings.CutPrefix(ref, "var."); ok && len(path) > 0 {
			parent := p.cfgModule(path[:len(path)-1])
			if parent == nil {
				continue
			}
			call := parent.ModuleCalls[path[len(path)-1]]
			name, _, _ := strings.Cut(v, ".")
			if r := p.resolveKMS(references(call.Expressions[name]), path[:len(path)-1], depth+1); r != "" {
				return r
			}
		}
	}
	return ""
}

type linkedResource struct {
	res planResource
	how string
}

// linked returns the planned resources of type typ in the bucket's module instance that configure it:
// the configuration expression "bucket" references aws_s3_bucket.<name>.id or .bucket; or the known
// "bucket" value equals the bucket's name; or, only when the plan has no configuration for the resource,
// the module instance holds exactly one bucket.
func (p *planDoc) linked(bucket planResource, typ string) []linkedResource {
	path, pathOK := modulePath(bucket.ModuleAddress)
	bucketsInModule := 0
	for _, r := range p.ResourceChanges {
		if r.Mode == "managed" && r.Type == "aws_s3_bucket" && r.ModuleAddress == bucket.ModuleAddress && r.Change.After != nil {
			bucketsInModule++
		}
	}
	var out []linkedResource
	for _, r := range p.ResourceChanges {
		if r.Mode != "managed" || r.Type != typ || r.ModuleAddress != bucket.ModuleAddress || r.Change.After == nil || !sameIndex(r.Index, bucket.Index) {
			continue
		}
		var cr *cfgResource
		if pathOK {
			cr = p.cfgResource(path, r.Type, r.Name)
		}
		switch {
		case cr != nil && referencesBucket(references(cr.Expressions["bucket"]), bucket.Name):
			out = append(out, linkedResource{r, "bucket = aws_s3_bucket." + bucket.Name})
		case knownBucketName(r) != "" && knownBucketName(r) == knownBucketName(bucket):
			out = append(out, linkedResource{r, "bucket name " + knownBucketName(r)})
		case cr == nil && bucketsInModule == 1:
			out = append(out, linkedResource{r, "same module, single bucket"})
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].res.Address < out[j].res.Address })
	return out
}

func knownBucketName(r planResource) string {
	s, _ := r.Change.After["bucket"].(string)
	return s
}

func referencesBucket(refs []string, name string) bool {
	for _, ref := range refs {
		rest, ok := strings.CutPrefix(ref, "aws_s3_bucket."+name)
		if !ok {
			continue
		}
		if strings.HasPrefix(rest, "[") {
			if _, after, found := strings.Cut(rest, "]"); found {
				rest = after
			}
		}
		if rest == ".id" || rest == ".bucket" {
			return true
		}
	}
	return false
}

func sameIndex(a, b json.RawMessage) bool {
	norm := func(m json.RawMessage) string {
		s := strings.TrimSpace(string(m))
		if s == "null" {
			return ""
		}
		return s
	}
	return norm(a) == norm(b)
}

// references returns the "references" of a Terraform JSON expression.
func references(raw json.RawMessage) []string {
	var e struct {
		References []string `json:"references"`
	}
	if len(raw) == 0 || json.Unmarshal(raw, &e) != nil {
		return nil
	}
	return e.References
}

// modulePath turns `module.a["x"].module.b` into [a b] (instance keys dropped: configuration is per
// module call, not per instance).
func modulePath(addr string) ([]string, bool) {
	var path []string
	for addr != "" {
		rest, ok := strings.CutPrefix(addr, "module.")
		if !ok {
			return nil, false
		}
		end := strings.IndexAny(rest, ".[")
		if end < 0 {
			return append(path, rest), true
		}
		path = append(path, rest[:end])
		rest = rest[end:]
		if strings.HasPrefix(rest, "[") {
			close := closingBracket(rest)
			if close < 0 {
				return nil, false
			}
			rest = rest[close+1:]
		}
		if rest == "" {
			break
		}
		addr, ok = strings.CutPrefix(rest, ".")
		if !ok {
			return nil, false
		}
	}
	return path, true
}

// closingBracket returns the index of the "]" closing s[0] == "[", skipping quoted strings.
func closingBracket(s string) int {
	inStr, esc := false, false
	for i := 1; i < len(s); i++ {
		c := s[i]
		switch {
		case esc:
			esc = false
		case inStr && c == '\\':
			esc = true
		case c == '"':
			inStr = !inStr
		case !inStr && c == ']':
			return i
		}
	}
	return -1
}

func (p *planDoc) cfgModule(path []string) *cfgModule {
	m := p.Configuration.RootModule
	for _, name := range path {
		if m == nil {
			return nil
		}
		call, ok := m.ModuleCalls[name]
		if !ok {
			return nil
		}
		m = &call.Module
	}
	return m
}

func (p *planDoc) cfgResource(path []string, typ, name string) *cfgResource {
	m := p.cfgModule(path)
	if m == nil {
		return nil
	}
	for i := range m.Resources {
		r := &m.Resources[i]
		if r.Mode == "managed" && r.Type == typ && r.Name == name {
			return r
		}
	}
	return nil
}
