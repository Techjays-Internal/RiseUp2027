package gates

import (
	"encoding/json"
	"os"
	"strings"
	"testing"

	"infra-pilot/internal/config"
)

// Trivy 0.76 names module.data.aws_s3_bucket.this like this in its plan scan (captured from a real
// `trivy config` run on testdata/plan-s3-split.json; Trivy trims ".data" before hashing).
const splitBucket = "aws_s3_bucket.this_22884db148f0ffb0d830ba431102b0b5"

var splitIDs = []string{"AWS-0086", "AWS-0087", "AWS-0091", "AWS-0093", "AWS-0132"}

func loadPlan(t *testing.T) map[string]any {
	t.Helper()
	b, err := os.ReadFile("testdata/plan-s3-split.json")
	if err != nil {
		t.Fatal(err)
	}
	var m map[string]any
	if err := json.Unmarshal(b, &m); err != nil {
		t.Fatal(err)
	}
	return m
}

// change returns the resource_changes entry with the given address (nil when absent).
func change(plan map[string]any, addr string) map[string]any {
	for _, r := range plan["resource_changes"].([]any) {
		if rc := r.(map[string]any); rc["address"] == addr {
			return rc
		}
	}
	return nil
}

func after(plan map[string]any, addr string) map[string]any {
	return change(plan, addr)["change"].(map[string]any)["after"].(map[string]any)
}

func dropChange(plan map[string]any, addr string) {
	var keep []any
	for _, r := range plan["resource_changes"].([]any) {
		if r.(map[string]any)["address"] != addr {
			keep = append(keep, r)
		}
	}
	plan["resource_changes"] = keep
}

func findingsFor(resource string, ids ...string) []Finding {
	var fs []Finding
	for _, id := range ids {
		fs = append(fs, Finding{Tool: "trivy", ID: id, Severity: "HIGH", Resource: resource, Blocking: true})
	}
	return fs
}

const (
	pab = "module.data.aws_s3_bucket_public_access_block.this"
	sse = "module.data.aws_s3_bucket_server_side_encryption_configuration.this"
)

// twoBuckets is module.store with buckets "logs" and "assets"; only "assets" has a public access block.
func twoBuckets() map[string]any {
	rc := func(typ, name string, after map[string]any) map[string]any {
		return map[string]any{"address": "module.store." + typ + "." + name, "module_address": "module.store", "mode": "managed",
			"type": typ, "name": name, "change": map[string]any{"actions": []any{"create"}, "after": after}}
	}
	cfg := func(typ, name string, expr map[string]any) map[string]any {
		return map[string]any{"address": typ + "." + name, "mode": "managed", "type": typ, "name": name, "expressions": expr}
	}
	all := map[string]any{"block_public_acls": true, "block_public_policy": true, "ignore_public_acls": true, "restrict_public_buckets": true}
	return map[string]any{
		"resource_changes": []any{
			rc("aws_s3_bucket", "logs", map[string]any{"bucket": "demo-logs"}),
			rc("aws_s3_bucket", "assets", map[string]any{"bucket": "demo-assets"}),
			rc("aws_s3_bucket_public_access_block", "assets", all),
		},
		"configuration": map[string]any{"root_module": map[string]any{"module_calls": map[string]any{"store": map[string]any{
			"source": "./store", "module": map[string]any{"resources": []any{
				cfg("aws_s3_bucket", "logs", map[string]any{}),
				cfg("aws_s3_bucket", "assets", map[string]any{}),
				cfg("aws_s3_bucket_public_access_block", "assets", map[string]any{"bucket": map[string]any{"references": []any{"aws_s3_bucket.assets.id", "aws_s3_bucket.assets"}}}),
			}}}}}},
	}
}

func TestVerifyPlanFalsePositives(t *testing.T) {
	logsName := "aws_s3_bucket." + trivyResourceName("module.store.aws_s3_bucket.logs", "aws_s3_bucket", "logs")
	assetsName := "aws_s3_bucket." + trivyResourceName("module.store.aws_s3_bucket.assets", "aws_s3_bucket", "assets")
	cases := []struct {
		name     string
		plan     map[string]any
		findings []Finding
		verified []string // "ID resource" expected verified; every other finding must be unchanged
	}{
		{"a: module bucket with full public access block and SSE-KMS", loadPlan(t), findingsFor(splitBucket, splitIDs...),
			[]string{"AWS-0086 " + splitBucket, "AWS-0087 " + splitBucket, "AWS-0091 " + splitBucket, "AWS-0093 " + splitBucket, "AWS-0132 " + splitBucket}},
		{"a2: full plan address is accepted too", loadPlan(t), findingsFor("module.data.aws_s3_bucket.this", "AWS-0086"),
			[]string{"AWS-0086 module.data.aws_s3_bucket.this"}},
		{"b: one public access block setting false", func() map[string]any {
			p := loadPlan(t)
			after(p, pab)["restrict_public_buckets"] = false
			return p
		}(), findingsFor(splitBucket, splitIDs...), []string{"AWS-0132 " + splitBucket}},
		{"b2: setting unknown until apply is not evidence", func() map[string]any {
			p := loadPlan(t)
			delete(after(p, pab), "ignore_public_acls")
			return p
		}(), findingsFor(splitBucket, "AWS-0086"), nil},
		{"c: no public access block resource", func() map[string]any {
			p := loadPlan(t)
			dropChange(p, pab)
			return p
		}(), findingsFor(splitBucket, splitIDs...), []string{"AWS-0132 " + splitBucket}},
		{"d: AES256 instead of aws:kms", func() map[string]any {
			p := loadPlan(t)
			rule := after(p, sse)["rule"].([]any)[0].(map[string]any)
			rule["apply_server_side_encryption_by_default"].([]any)[0].(map[string]any)["sse_algorithm"] = "AES256"
			return p
		}(), findingsFor(splitBucket, "AWS-0132"), nil},
		{"d2: KMS key unknown and not configured from a KMS key", func() map[string]any {
			p := loadPlan(t)
			calls := p["configuration"].(map[string]any)["root_module"].(map[string]any)["module_calls"].(map[string]any)
			calls["data"].(map[string]any)["expressions"].(map[string]any)["kms_key_arn"] = map[string]any{"references": []any{"module.secrets.arn", "module.secrets"}}
			calls["secrets"] = map[string]any{"source": "./secrets", "module": map[string]any{}}
			return p
		}(), findingsFor(splitBucket, "AWS-0132"), nil},
		{"d3: known kms_master_key_id", func() map[string]any {
			p := loadPlan(t)
			rule := after(p, sse)["rule"].([]any)[0].(map[string]any)
			rule["apply_server_side_encryption_by_default"].([]any)[0].(map[string]any)["kms_master_key_id"] = "arn:aws:kms:us-east-1:000000000000:key/example"
			delete(change(p, sse)["change"].(map[string]any), "after_unknown")
			delete(p, "configuration")
			return p
		}(), findingsFor(splitBucket, "AWS-0132"), []string{"AWS-0132 " + splitBucket}},
		{"e: unrelated IDs untouched", loadPlan(t),
			append(findingsFor(splitBucket, "AWS-0089", "AWS-0090", "AWS-0094"),
				Finding{Tool: "checkov", ID: "AWS-0086", Resource: splitBucket, Blocking: true}), nil},
		{"f: two buckets in one module, one with a block", twoBuckets(),
			append(findingsFor(logsName, "AWS-0086", "AWS-0093"), findingsFor(assetsName, "AWS-0086", "AWS-0093")...),
			[]string{"AWS-0086 " + assetsName, "AWS-0093 " + assetsName}},
		{"g: unreadable plan changes nothing", nil, findingsFor(splitBucket, splitIDs...), nil},
	}
	for _, tc := range cases {
		t.Run(tc.name, func(t *testing.T) {
			var b []byte
			if tc.plan != nil {
				b, _ = json.Marshal(tc.plan)
			}
			in := append([]Finding(nil), tc.findings...)
			out := verifyPlanFalsePositives(append([]Finding(nil), tc.findings...), b)
			want := map[string]bool{}
			for _, v := range tc.verified {
				want[v] = true
			}
			for i, f := range out {
				key := f.ID + " " + f.Resource
				if f.Tool == "trivy" && want[key] {
					if f.Verified == "" || f.Blocking || !strings.HasPrefix(f.Verified, "verified false positive: module.") {
						t.Errorf("%s: want verified, got %+v", key, f)
					}
					delete(want, key)
					continue
				}
				if f != in[i] {
					t.Errorf("%s (%s): changed without evidence: %+v", key, f.Tool, f)
				}
			}
			for k := range want {
				t.Errorf("%s: not found", k)
			}
		})
	}
}

func TestVerifiedReasonNamesResourceAndSettings(t *testing.T) {
	b, _ := os.ReadFile("testdata/plan-s3-split.json")
	out := verifyPlanFalsePositives(findingsFor(splitBucket, "AWS-0086", "AWS-0132"), b)
	if r := out[0].Verified; !strings.Contains(r, pab) || !strings.Contains(r, "block_public_acls, block_public_policy, ignore_public_acls, restrict_public_buckets") {
		t.Errorf("public access block reason: %q", r)
	}
	if r := out[1].Verified; !strings.Contains(r, sse) || !strings.Contains(r, "aws:kms") || !strings.Contains(r, "module.kms.key_arn") {
		t.Errorf("encryption reason: %q", r)
	}
}

func TestTrivyResourceName(t *testing.T) {
	cases := map[string]string{
		"aws_vpc.this":                       "this",
		"module.network.aws_vpc.this":        "this_2f2ddf0a88990c1af949f4a0170a05bc", // seen in a real gate report
		"module.data.aws_s3_bucket.this":     "this_22884db148f0ffb0d830ba431102b0b5", // Trivy trims ".data"
		"module.network.aws_vpc.this[\"a\"]": "this_2f2ddf0a88990c1af949f4a0170a05bc",
	}
	for addr, want := range cases {
		typ := strings.Split(strings.TrimPrefix(addr, "module.network."), ".")[0]
		if strings.HasPrefix(addr, "module.data.") {
			typ = "aws_s3_bucket"
		}
		if got := trivyResourceName(addr, typ, "this"); got != want {
			t.Errorf("%s: got %s, want %s", addr, got, want)
		}
	}
}

func TestModulePath(t *testing.T) {
	cases := map[string]string{"": "", "module.a": "a", `module.a["x.y"].module.b`: "a/b", "module.a[0].module.b[1]": "a/b"}
	for in, want := range cases {
		got, ok := modulePath(in)
		if !ok || strings.Join(got, "/") != want {
			t.Errorf("%q: got %v %v, want %s", in, got, ok, want)
		}
	}
	if _, ok := modulePath("data.x"); ok {
		t.Error("non-module address accepted")
	}
}

// Verified false positives are not blocking, skip the register, and are counted on their own.
func TestFinaliseVerifiedCounts(t *testing.T) {
	rep := &Report{Environment: "dev", Findings: []Finding{
		{Tool: "trivy", ID: "AWS-0086", Resource: splitBucket, Verified: "verified false positive: x"},
		{Tool: "trivy", ID: "AWS-0089", Resource: splitBucket},
		{Tool: "trivy", ID: "AWS-0087", Resource: splitBucket, Blocking: true},
	}}
	finalise(rep, &config.Config{})
	b, a, adv := rep.Counts()
	if b != 1 || a != 0 || adv != 1 || rep.VerifiedCount() != 1 || !rep.Blocked {
		t.Errorf("counts: blocking %d accepted %d advisory %d verified %d blocked %v", b, a, adv, rep.VerifiedCount(), rep.Blocked)
	}
}
