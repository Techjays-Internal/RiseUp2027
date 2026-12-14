package config

import (
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"testing"
	"time"
)

func projectFile(t *testing.T, name string) string {
	_, file, _, _ := runtime.Caller(0)
	return filepath.Join(filepath.Dir(file), "..", "..", name)
}

func TestBuiltinProfiles(t *testing.T) {
	c := &Config{}
	dev, ok := c.Profile("")
	if !ok || len(dev.Requirements()) != 0 {
		t.Fatalf("dev (default) must exist and add no requirements (today's behaviour): %+v", dev)
	}
	st, ok := c.Profile("staging")
	if !ok || !st.NATGatewayPerAZ || st.MinReplicas < 2 || !st.DBMultiAZ || !st.DeletionProtection || !st.HTTPSViaCDN {
		t.Fatalf("staging must be production-shaped: %+v", st)
	}
	if _, ok := c.Profile("qa"); ok {
		t.Fatal("unknown environments have no profile")
	}
	if err := c.CheckEnvironment("qa"); err == nil || !strings.Contains(err.Error(), "staging") {
		t.Fatalf("unknown environment must be refused with the known names, got %v", err)
	}
}

func TestProfilesFromYAMLReplaceBuiltins(t *testing.T) {
	dir := t.TempDir()
	p := filepath.Join(dir, FileName)
	y := "environments:\n  staging:\n    min_replicas: 3\n  perf:\n    min_replicas: 4\n    db_multi_az: true\n"
	if err := os.WriteFile(p, []byte(y), 0o644); err != nil {
		t.Fatal(err)
	}
	c, err := Load(p)
	if err != nil {
		t.Fatal(err)
	}
	st, _ := c.Profile("staging")
	if st.MinReplicas != 3 || st.DBMultiAZ {
		t.Errorf("a configured staging entry replaces the built-in entirely: %+v", st)
	}
	if pf, ok := c.Profile("perf"); !ok || pf.MinReplicas != 4 {
		t.Errorf("custom environment not loaded: %+v", pf)
	}
	if got := strings.Join(c.EnvironmentNames(), ","); got != "dev,perf,staging" {
		t.Errorf("names = %s", got)
	}
}

func TestProjectConfigsDefineStagingAndScopeRisks(t *testing.T) {
	for _, name := range []string{FileName, "infra-pilot.aws.yaml"} {
		c, err := Load(projectFile(t, name))
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		st, ok := c.Profile("staging")
		if !ok || !st.DBMultiAZ || !st.DeletionProtection || st.MinReplicas < 2 || !st.NATGatewayPerAZ {
			t.Errorf("%s: staging profile not production-shaped: %+v", name, st)
		}
		if dev, _ := c.Profile("dev"); len(dev.Requirements()) != 0 {
			t.Errorf("%s: dev profile must keep today's behaviour: %+v", name, dev)
		}
		// Production controls accepted for dev must NOT be accepted in staging.
		day := time.Date(2026, 12, 8, 12, 0, 0, 0, time.UTC) // inside every entry's validity window
		accepted := func(id, env, app, res string) string {
			r, _ := c.AcceptedFor(RiskQuery{ID: id, Env: env, App: app, Resource: res, Now: day})
			return r
		}
		devOnly := map[string][2]string{ // id -> app, resource of a finding the dev register must accept
			"CKV_AWS_157": {"shop", "module.db.aws_db_instance.this"},
			"CKV_AWS_293": {"shop", "module.db.aws_db_instance.this"},
			"AWS-0177":    {"shop", "aws_db_instance.this_abc"},
			"CKV_AWS_260": {"example-voting-app", `module.alb_vote.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"]`},
			"CKV_AWS_272": {"shop", "module.api.aws_lambda_function.this"},
			"CKV_AWS_39":  {"voting-eks", "module.eks.aws_eks_cluster.this"},
			"CKV_AWS_30":  {"shop", "module.redis.aws_elasticache_replication_group.this"},
		}
		for id, scope := range devOnly {
			if accepted(id, "dev", scope[0], scope[1]) == "" && name == "infra-pilot.aws.yaml" && id != "CKV_AWS_30" {
				t.Errorf("%s: %s should still be accepted in dev for %s", name, id, scope[0])
			}
			if r := accepted(id, "staging", scope[0], scope[1]); r != "" {
				t.Errorf("%s: dev-only %s must not apply to staging (got %q)", name, id, r)
			}
		}
		// Plan-time false positives apply in every environment, staging included.
		if c.Accepted("AWS-0178", "staging") == "" {
			t.Errorf("%s: AWS-0178 false positive should apply to staging too", name)
		}
		// Every exception that can expire names its owner (validate enforces it; this guards the files).
		for i, r := range c.AcceptedRisks {
			if r.Owner == "" {
				t.Errorf("%s: accepted_risks[%d] %v has no owner", name, i, r.IDs)
			}
			if strings.Contains(strings.ToLower(r.Reason), "all approvals") || strings.Contains(r.Reason, "auto accept") {
				t.Errorf("%s: accepted_risks[%d] quotes an informal approval instead of a formal record", name, i)
			}
		}
	}
	c, _ := Load(projectFile(t, "infra-pilot.aws.yaml"))
	r := c.Accepted("CKV_AWS_2", "staging")
	if r == "" || !strings.Contains(r, "Production requirement") {
		t.Errorf("staging HTTP-origin exception must state the production requirement: %q", r)
	}
	day := time.Date(2026, 12, 8, 12, 0, 0, 0, time.UTC)
	// One app's public-ALB exception must not let another app's load balancer through.
	if r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_260", Env: "dev", App: "llm-gateway-demo",
		Resource: `module.alb.aws_vpc_security_group_ingress_rule.listener["0.0.0.0/0"]`, Now: day}); r != "" {
		t.Errorf("llm-gateway-demo must not inherit another app's 0.0.0.0/0 exception: %q", r)
	}
	if r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_2", Env: "dev", App: "llm-gateway-demo", Resource: "module.alb.aws_lb_listener.http", Now: day}); r == "" {
		t.Error("llm-gateway-demo's own HTTP listener exception should apply in dev")
	}
	if r, _ := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_2", Env: "dev", App: "unknown-app", Resource: "module.alb.aws_lb_listener.http", Now: day}); r != "" {
		t.Errorf("an app without its own entry must not get the HTTP load balancer exception: %q", r)
	}
	if _, expired := c.AcceptedFor(RiskQuery{ID: "CKV_AWS_2", Env: "dev", App: "llm-gateway-demo", Resource: "module.alb.aws_lb_listener.http",
		Now: time.Date(2027, 4, 1, 0, 0, 0, 0, time.UTC)}); expired == "" {
		t.Error("the llm-gateway-demo exception must expire after 2027-03-31 (renewed 2026-12-14)")
	}
	if c.Targets.AWS.AccountID != "" || c.Targets.AWS.StateBucket != "" {
		t.Errorf("infra-pilot.aws.yaml must not commit the account ID or state bucket: %+v", c.Targets.AWS)
	}
}

func TestRiskRegisterRejectsUnknownEnvironment(t *testing.T) {
	c := &Config{LLM: LLM{Provider: "claude-code"}, AcceptedRisks: []AcceptedRisk{{IDs: []string{"X"}, Environments: []string{"stagign"}, Reason: "typo"}}}
	c.defaults()
	if err := c.validate(); err == nil {
		t.Fatal("a risk scoped to an unknown environment (typo) must be rejected")
	}
}

func TestDeploymentNames(t *testing.T) {
	cases := []struct{ app, env, want string }{
		{"shop", "", "shop"},
		{"shop", "dev", "shop"},
		{"shop", "staging", "shop-staging"},
		{"shop-staging", "staging", "shop-staging"}, // already the deployment name
	}
	for _, c := range cases {
		if got := DeploymentName(c.app, c.env); got != c.want {
			t.Errorf("DeploymentName(%q,%q) = %q, want %q", c.app, c.env, got, c.want)
		}
	}
	if BaseApp("shop-staging", "staging") != "shop" || BaseApp("shop", "dev") != "shop" {
		t.Error("BaseApp")
	}
}

func TestStateBucketIsResolvedNotCommitted(t *testing.T) {
	if got := RegionCode("us-east-1"); got != "use1" {
		t.Errorf("RegionCode = %s", got)
	}
	if got := RegionCode("eu-west-2"); got != "euw2" {
		t.Errorf("RegionCode = %s", got)
	}
	c := &Config{Targets: Targets{AWS: AWSTarget{Region: "us-east-1"}}}
	t.Setenv(StateBucketEnv, "")
	if c.AWSStateBucket() != "" {
		t.Error("no account, no bucket: nothing can be derived yet")
	}
	c.Targets.AWS.AccountID = "123456789012"
	// The derived name equals the name earlier versions committed, so existing state is found.
	if got := c.AWSStateBucket(); got != "infra-pilot-state-123456789012-use1" {
		t.Errorf("derived bucket = %s", got)
	}
	c.Targets.AWS.StateBucket = "configured"
	if c.AWSStateBucket() != "configured" {
		t.Error("targets.aws.state_bucket wins over the derived name")
	}
	t.Setenv(StateBucketEnv, "from-env")
	if c.AWSStateBucket() != "from-env" {
		t.Error("INFRA_PILOT_STATE_BUCKET wins over configuration")
	}
}

func TestEmulatorKeepsFixedAccountAndBucket(t *testing.T) {
	c := &Config{Targets: Targets{AWS: AWSTarget{Emulator: true}}}
	c.defaults()
	if c.Targets.AWS.AccountID != "000000000000" || c.Targets.AWS.StateBucket != "infra-pilot-state" {
		t.Errorf("emulator defaults changed: %+v", c.Targets.AWS)
	}
	real := &Config{}
	real.defaults()
	if real.Targets.AWS.AccountID != "" || real.Targets.AWS.StateBucket != "" {
		t.Errorf("a real account must resolve its ID at run time, not default to a fake one: %+v", real.Targets.AWS)
	}
}
