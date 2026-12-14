package triage

import (
	"context"
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"

	"infra-pilot/internal/agent"
	"infra-pilot/internal/llm"
)

func TestReadOnlyAWS(t *testing.T) {
	allowed := []string{
		"ecs describe-services --cluster shop --services api",
		"ecs list-tasks --cluster shop --desired-status STOPPED",
		"logs filter-log-events --log-group-name /ecs/shop/api --filter-pattern ERROR",
		"logs tail /ecs/shop/api --since 10m",
		"cloudwatch get-metric-statistics --namespace AWS/ECS --metric-name MemoryUtilization",
		"elbv2 describe-target-health --target-group-arn arn:x",
		"lambda get-function-configuration --function-name f",
		// LLM stack evidence (2026-12-06): load balancer health and metrics, percentiles, log reads
		"elbv2 describe-target-groups --target-group-arns arn:aws:elasticloadbalancing:us-east-1:0:targetgroup/shop-gateway/1 --output json",
		"elbv2 describe-target-health --target-group-arn arn:aws:elasticloadbalancing:us-east-1:0:targetgroup/shop-gateway/1 --output json",
		"cloudwatch get-metric-statistics --namespace AWS/ApplicationELB --metric-name HTTPCode_ELB_502_Count --statistics Sum --dimensions Name=LoadBalancer,Value=app/shop-alb/1",
		"cloudwatch get-metric-statistics --namespace AWS/ApplicationELB --metric-name TargetResponseTime --extended-statistics p95 --dimensions Name=LoadBalancer,Value=app/a/1 Name=TargetGroup,Value=targetgroup/t/1",
		"cloudwatch get-metric-data --metric-data-queries [] --start-time 2026-12-06T09:00:00Z --end-time 2026-12-06T09:30:00Z",
		"logs tail /ecs/shop/gateway --since 1h --format short",
		"logs filter-log-events --log-group-name /ecs/shop/model --filter-pattern ?OOM",
		"application-autoscaling describe-scalable-targets --service-namespace ecs",
	}
	for _, c := range allowed {
		if err := ReadOnlyAWS(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
	denied := map[string]string{
		"ecs update-service --cluster shop --service api --desired-count 0": "not read-only",
		"ecs delete-service --cluster shop --service api":                   "not read-only",
		"secretsmanager get-secret-value --secret-id db":                    "not allowed",
		"ssm get-parameter --name x --with-decryption":                      "not allowed",
		"s3api get-object --bucket b --key k out":                           "not allowed",
		"dynamodb get-item --table-name t --key {}":                         "secret values, application data",
		"lambda get-function --function-name f":                             "secret values, application data",
		"ecr get-login-password":                                            "secret values, application data",
		"ecs describe-services --profile prod":                              "--profile",
		"ecs describe-services --endpoint-url=http://evil":                  "--endpoint-url",
		"ecs describe-services --region eu-west-1":                          "--region",
		"ecs describe-services --cli-input-json file:///etc/passwd":         "--cli-input-json",
		"logs filter-log-events --log-group-name fileb://x":                 "file://",
		"iam list-roles": "not allowed",
		"ecs":            "give a service and an operation",
		// security review 2026-12-05: credentials, presigned data URLs, local writes, abbreviations
		"eks get-token --cluster-name shop":                                                  "secret values, application data",
		"ecr get-download-url-for-layer --repository-name r --layer-digest sha":              "secret values, application data",
		"lambda get-layer-version --layer-name l --version-number 1":                         "secret values, application data",
		"apigatewayv2 get-export --api-id a --output-type JSON --specification OAS30 /tmp/x": "secret values, application data",
		"ecs describe-services --prof prod":                                                  "--profile",
		"ecs describe-services --endpoint=http://evil":                                       "--endpoint-url",
		"ecs describe-services --debug":                                                      "--debug",
		"ecs describe-services --no-verify-ssl":                                              "--no-verify-ssl",
		"ecs describe-services --ca-bundle /tmp/ca.pem":                                      "--ca-bundle",
		"logs tail /ecs/shop/api --follow":                                                   "--follow",
		"logs tail /ecs/shop/api -f":                                                         "-f",
		// LLM stack (2026-12-06): writes to the load balancer, alarms, logs, scaling and tasks stay refused
		"elbv2 modify-target-group --target-group-arn arn:x --health-check-path /":                    "not read-only",
		"elbv2 deregister-targets --target-group-arn arn:x --targets Id=10.0.1.7":                     "not read-only",
		"elbv2 modify-listener --listener-arn arn:x --default-actions Type=fixed-response":            "not read-only",
		"elbv2 delete-load-balancer --load-balancer-arn arn:x":                                        "not read-only",
		"cloudwatch put-metric-data --namespace X --metric-name Y --value 1":                          "not read-only",
		"cloudwatch set-alarm-state --alarm-name a --state-value OK --state-reason x":                 "not read-only",
		"cloudwatch delete-alarms --alarm-names a":                                                    "not read-only",
		"cloudwatch disable-alarm-actions --alarm-names a":                                            "not read-only",
		"logs delete-log-group --log-group-name /ecs/shop/model":                                      "not read-only",
		"logs put-retention-policy --log-group-name /ecs/shop/model --retention-in-days 1":            "not read-only",
		"logs start-live-tail --log-group-identifiers /ecs/shop/model":                                "not read-only",
		"ecs stop-task --cluster shop --task t1":                                                      "not read-only",
		"ecs execute-command --cluster shop --task t1 --command sh --interactive":                     "not read-only",
		"ecs update-service --cluster shop --service model --desired-count 0":                         "not read-only",
		"application-autoscaling register-scalable-target --service-namespace ecs --max-capacity 0":   "not read-only",
		"application-autoscaling put-scaling-policy --policy-name p --service-namespace ecs":          "not read-only",
		"cloudwatch get-metric-statistics --namespace AWS/ApplicationELB --region us-west-2":          "--region",
		"logs tail /ecs/shop/gateway --since 1h --profile prod":                                       "--profile",
		"logs filter-log-events --log-group-name /ecs/shop/model --cli-input-json file:///tmp/q.json": "--cli-input-json",
		"secretsmanager get-secret-value --secret-id litellm-master-key":                              "not allowed",
	}
	for c, want := range denied {
		err := ReadOnlyAWS(strings.Fields(c))
		if err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%q: want error containing %q, got %v", c, want, err)
		}
	}
}

func TestReadOnlyKubectl(t *testing.T) {
	allowed := []string{"get pods -o wide", "describe deployment/api", "logs deployment/api --tail=100 --previous",
		"get events --sort-by=.lastTimestamp", "rollout status deployment/api", "rollout history deployment/api", "top pods",
		"get pods -l app=api", "get pods --selector=app=api", "logs pod/api-config-file --since=10m",
		"describe pod api-1 -c web", "get deploy,svc,ingress -o wide", "get pods -o yaml", "get deployment/api -o json",
		"get pods -o name", "get svc -o jsonpath={.items[*].spec.ports}", "get events -o json"}
	for _, c := range allowed {
		if err := ReadOnlyKubectl(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
	denied := []string{"delete pod api-1", "exec api-1 -- sh", "scale deployment/api --replicas=0", "apply -f x.yaml",
		"edit deployment/api", "port-forward svc/api 8080", "rollout undo deployment/api", "rollout restart deployment/api",
		"get secrets", "get secret/db -o yaml", "describe secrets", "get pods,secrets", "get all", "get pods --kubeconfig /tmp/k",
		"get pods --context=prod", "get pods --as=admin", "get --raw /api/v1/namespaces/default/secrets", "",
		// security review 2026-12-05: secret kinds with versions, other servers, local file reads and writes, blocking
		"get secrets.v1", "get secret.v1./db", "get Secrets", "describe pods,Secret/db", "get pods -shttps://evil",
		"get -f /etc/passwd", "get -f/etc/passwd", "get --filename=/tmp/x", "get -k ./overlay",
		"get pods -o go-template-file=/etc/passwd", "get pods -o=jsonpath-file=/tmp/t", "get pods --template=/tmp/t",
		"get pods --log-file=/tmp/x", "get pods --cache-dir=/tmp/c", "get pods --profile=cpu --profile-output=/tmp/p",
		"get pods --insecure-skip-tls-verify", "get pods --certificate-authority=/tmp/ca", "logs deployment/api -f",
		"logs deployment/api --follow", "get pods -w", "get pods --watch", "get pods --kube=/tmp/k",
		// SEC-05 (audit 2026-12-14): other namespaces, ConfigMaps, and output formats that print env values
		"get pods -n kube-system", "get pods --namespace=kube-system", "get pods --namespace kube-system", "get pods -nkube-system",
		"get pods -n=kube-system", "get pods -A", "get pods --all-namespaces", "get pods --all-namespaces=true",
		"get configmaps", "get cm", "get configmap/app-env -o yaml", "describe cm/app-env", "get pods,ConfigMaps", "get configmaps.v1",
		"get pods -o jsonpath={.items[*].spec.containers[*].env}", "get deploy/api -o=custom-columns=E:.spec", "get po -ogo-template={{.}}",
		"get sts --output=jsonpath={..value}", "rollout history deployment/api -o yaml"}
	for _, c := range denied {
		if err := ReadOnlyKubectl(strings.Fields(c)); err == nil {
			t.Errorf("%q must be denied", c)
		}
	}
}

// seqLLM answers investigation steps from a script, then the triage proposal.
type seqLLM struct {
	steps    []string
	proposal AIProposal
	reqs     []llm.Request
}

func (s *seqLLM) Name() string { return "seq" }
func (s *seqLLM) Complete(_ context.Context, r llm.Request) (*llm.Response, error) {
	s.reqs = append(s.reqs, r)
	if strings.Contains(string(r.Schema), `"findings"`) && len(s.steps) > 0 {
		a := s.steps[0]
		s.steps = s.steps[1:]
		return &llm.Response{JSON: json.RawMessage(a)}, nil
	}
	b, _ := json.Marshal(s.proposal)
	return &llm.Response{JSON: b}, nil
}

func TestTriageInvestigatesReadOnlyBeforeProposing(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	ai := &seqLLM{proposal: rollback, steps: []string{
		`{"thought":"which revisions exist","action":"aws_read","args":[{"name":"command","value":"ecs list-task-definitions --family-prefix shop-api"}],"findings":""}`,
		`{"thought":"try to fix it directly","action":"aws_read","args":[{"name":"command","value":"ecs update-service --cluster shop --service api --desired-count 2"}],"findings":""}`,
		`{"thought":"compare with the spec","action":"service_spec","args":[{"name":"service","value":"api"}],"findings":""}`,
		`{"thought":"enough","action":"finish","args":[],"findings":"revision 7 sets a 6 MiB hard limit; revision 6 exists and deploy.yaml asks for 512 MiB"}`,
	}}
	h.tr.LLM = ai
	h.tr.InvestigateSteps = 10
	before := len(h.cli.mutations())
	res, err := h.tr.Run(context.Background())
	if err != nil {
		t.Fatalf("triage: %v", err)
	}
	inv := res.Investigation
	if inv == nil || inv.StoppedBy != "finish" || len(inv.Steps) != 4 || inv.ToolErrors != 1 {
		t.Fatalf("investigation = %+v", inv)
	}
	if !strings.Contains(inv.Steps[1].Error, "not read-only") {
		t.Fatalf("the write attempt must be refused by the guard: %q", inv.Steps[1].Error)
	}
	// The only mutation is the approved runbook (one update-service), never the AI's attempt.
	m := h.cli.mutations()[before:]
	if len(m) != 1 || strings.Contains(m[0], "--desired-count 2") {
		t.Fatalf("mutations = %v", m)
	}
	last := ai.reqs[len(ai.reqs)-1].Prompt
	if !strings.Contains(last, "Investigation (read-only tool calls by the AI)") || !strings.Contains(last, "6 MiB hard limit") {
		t.Fatal("the proposal must see the investigation findings")
	}
	if _, err := os.Stat(filepath.Join(res.Dir, "investigation.md")); err != nil {
		t.Fatal("investigation.md missing")
	}
	if !strings.Contains(inv.Steps[2].Result, "memory 512 MiB") {
		t.Fatalf("service_spec result: %q", inv.Steps[2].Result)
	}
}

func TestReadOnlyAWSCloudTrailAndECR(t *testing.T) {
	q := "--query " + CloudTrailQuery
	allowed := []string{
		"cloudtrail lookup-events --lookup-attributes AttributeKey=ReadOnly,AttributeValue=false --start-time 2026-12-06T03:15:00Z --max-items 200 " + q + " --output json",
		"cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=UpdateService --query=" + CloudTrailQuery,
		"cloudtrail describe-trails",
		"cloudtrail get-trail-status --name t",
		"ecr describe-images --registry-id 111122223333 --repository-name shop/api --image-ids imageTag=2.0.1 --output json",
		"ecs describe-task-definition --task-definition shop-api:7",
	}
	for _, c := range allowed {
		if err := ReadOnlyAWS(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
	denied := map[string]string{
		// lookup-events without the projection would return request parameters (secret values)
		"cloudtrail lookup-events --lookup-attributes AttributeKey=EventName,AttributeValue=PutParameter":         "fixed --query",
		"cloudtrail lookup-events --query Events[].CloudTrailEvent":                                               "fixed --query",
		"cloudtrail lookup-events " + q + " --query Events[].CloudTrailEvent":                                     "fixed --query",
		"cloudtrail lookup-events --qu " + CloudTrailQuery:                                                        "fixed --query",
		"cloudtrail get-query-results --query-id x":                                                               "secret values, application data",
		"cloudtrail stop-logging --name t":                                                                        "not read-only",
		"cloudtrail delete-trail --name t":                                                                        "not read-only",
		"cloudtrail update-trail --name t --no-is-multi-region-trail":                                             "not read-only",
		"cloudtrail put-event-selectors --trail-name t --event-selectors []":                                      "not read-only",
		"cloudtrail create-trail --name t --s3-bucket-name b":                                                     "not read-only",
		"cloudtrail start-query --query-statement x":                                                              "not read-only",
		"ecr put-image --repository-name shop/api --image-tag 2.0.1 --image-manifest x":                           "not read-only",
		"ecr batch-delete-image --repository-name shop/api --image-ids imageTag=2.0.1":                            "not read-only",
		"ecr get-download-url-for-layer --repository-name shop/api --layer-digest sha256:x":                       "secret values, application data",
		"ecs register-task-definition --family shop-api --container-definitions []":                               "not read-only",
		"ecs update-service --cluster shop --service api --task-definition shop-api:6":                            "not read-only",
		"lambda update-function-code --function-name f --zip-file fileb://x.zip":                                  "not read-only",
		"lambda update-function-configuration --function-name f --timeout 900":                                    "not read-only",
		"application-autoscaling register-scalable-target --service-namespace ecs --resource-id service/shop/api": "not read-only",
		"elbv2 modify-listener --listener-arn arn:x --default-actions Type=fixed-response":                        "not read-only",
		"elbv2 modify-target-group --target-group-arn arn:x --health-check-path /":                                "not read-only",
		"ssm put-parameter --name /shop/dev/x --value y --overwrite":                                              "not allowed",
		"secretsmanager put-secret-value --secret-id db --secret-string x":                                        "not allowed",
		"cloudtrail lookup-events " + q + " --cli-input-json file:///tmp/x":                                       "--cli-input-json",
	}
	for c, want := range denied {
		err := ReadOnlyAWS(strings.Fields(c))
		if err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%q must be denied (%s): %v", c, want, err)
		}
	}
	// The investigation's aws_read adds the projection when the model omits it.
	got := withCloudTrailQuery(strings.Fields("cloudtrail lookup-events --max-items 50"))
	if ReadOnlyAWS(got) != nil || got[len(got)-1] != CloudTrailQuery {
		t.Fatalf("withCloudTrailQuery = %v", got)
	}
	if other := withCloudTrailQuery(strings.Fields("cloudtrail lookup-events --query Events")); ReadOnlyAWS(other) == nil {
		t.Fatal("a model-chosen projection must still be refused")
	}
}

func TestRecentChangesTool(t *testing.T) {
	h := healthyHarness(t, scaleAPI)
	h.tr.Alerts = []Alert{p95Alarm()}
	h.cli.rules = append([][2]string{{"cloudtrail lookup-events", trailJSON}}, h.cli.rules...)
	var rc interface {
		Run(context.Context, map[string]string) (string, error)
	}
	for _, tl := range h.tr.Tools() {
		if tl.Name() == "recent_changes" {
			rc = tl
		}
	}
	if rc == nil {
		t.Fatal("recent_changes tool missing")
	}
	out, err := rc.Run(context.Background(), map[string]string{"window": "1h"})
	if err != nil || !strings.Contains(out, "25m before the alarm") || !strings.Contains(out, "Window: 1h0m0s before the alarm") {
		t.Fatalf("recent_changes: %v\n%s", err, out)
	}
}

// Review findings 2026-12-12: environment values in task definitions and Lambda configurations
// are redacted before the model sees them (only harmless names such as *_ROUTE, *_SHA256 and
// LOG_LEVEL keep their values: they are evidence), and boot console output / user data is denied.
func TestAWSReadRedactsEnvironmentValues(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("testdata", "task-definition-secrets.json"))
	if err != nil {
		t.Fatal(err)
	}
	h := healthyHarness(t, scaleAPI)
	h.cli.rules = append([][2]string{
		{"describe-task-definition", string(raw)},
		{"get-function-configuration", `{"FunctionName":"f","Environment":{"Variables":{"API_TOKEN":"fixture-lambda-5","STAGE":"dev","OPAQUE":"fixture-lambda-6"}}}`},
	}, h.cli.rules...)
	var awsRead agent.Tool
	for _, tl := range h.tr.Tools() {
		if tl.Name() == "aws_read" {
			awsRead = tl
		}
	}
	if awsRead == nil {
		t.Fatal("aws_read tool missing")
	}
	out, err := awsRead.Run(context.Background(), map[string]string{"command": "ecs describe-task-definition --task-definition shop-api:7"})
	if err != nil {
		t.Fatal(err)
	}
	for _, leak := range []string{"fixture-db-pass-1", "fixture-master-2", "fixture-signing-3", "fixture-flags-4"} {
		if strings.Contains(out, leak) {
			t.Errorf("environment value leaked: %s\n%s", leak, out)
		}
	}
	for _, keep := range []string{`"local"`, `"9c41e07d"`, `"info"`, "parameter/shop/db-url", `"DB_PASSWORD"`, "shop/api:1.9.0"} {
		if !strings.Contains(out, keep) {
			t.Errorf("evidence lost: %s\n%s", keep, out)
		}
	}
	out, err = awsRead.Run(context.Background(), map[string]string{"command": "lambda get-function-configuration --function-name f"})
	if err != nil || strings.Contains(out, "fixture-lambda-5") || strings.Contains(out, "fixture-lambda-6") || !strings.Contains(out, `"dev"`) {
		t.Fatalf("lambda environment: %v\n%s", err, out)
	}

	// Output with no environment is returned unchanged; output that is not JSON is withheld.
	if got, err := RedactEnvValues(`{"taskDefinition":{"cpu":"256"}}`); err != nil || got != `{"taskDefinition":{"cpu":"256"}}` {
		t.Fatalf("unchanged output: %q %v", got, err)
	}
	if _, err := RedactEnvValues("ENVIRONMENT\tDB_PASSWORD\tplain"); err == nil {
		t.Fatal("non-JSON environment output must be withheld")
	}

	for c, want := range map[string]string{
		"ec2 get-console-output --instance-id i-1":                                                                          "not allowed",
		"ec2 describe-instance-attribute --instance-id i-1 --attribute userData":                                            "not allowed",
		"ecs describe-task-definition --task-definition x --output text":                                                    "--output json",
		"ecs describe-task-definition --task-definition x --output=yaml":                                                    "--output json",
		"lambda get-function-configuration --function-name f --output table":                                                "--output json",
		"ecs describe-task-definition --task-definition x --query taskDefinition.containerDefinitions[0].{env:environment}": "--query is not allowed",
		"lambda get-function-configuration --function-name f --query Environment.Variables":                                 "--query is not allowed",
		"ecs describe-tasks --cluster c --tasks t --qu containers":                                                          "--query is not allowed",
		// SEC-04: a wildcard projection drops the "environment" key; every --query is refused
		"ecs describe-task-definition --task-definition x --query taskDefinition.containerDefinitions[0].*":    "--query is not allowed",
		"ecs describe-task-definition --task-definition x --query=taskDefinition.containerDefinitions[].image": "--query is not allowed",
		// SEC-11: launch templates and configurations return UserData
		"ec2 get-launch-template-data --instance-id i-1":                  "not allowed",
		"ec2 describe-launch-template-versions --launch-template-id lt-1": "not allowed",
		"autoscaling describe-launch-configurations":                      "not allowed",
	} {
		if err := ReadOnlyAWS(strings.Fields(c)); err == nil || !strings.Contains(err.Error(), want) {
			t.Errorf("%q: want error containing %q, got %v", c, want, err)
		}
	}
	for _, c := range []string{
		"ecs describe-task-definition --task-definition x --output json",
		"ecs describe-services --cluster c --services api --query services[0].events",
	} {
		if err := ReadOnlyAWS(strings.Fields(c)); err != nil {
			t.Errorf("%q should be allowed: %v", c, err)
		}
	}
}

// SEC-04 (audit 2026-12-14): redaction is by shape, so a projection or another parent key cannot
// hide environment values from it.
func TestRedactEnvValuesByShape(t *testing.T) {
	cases := []struct {
		name, in string
		leak     []string
		keep     []string
	}{
		{"wildcard projection of a container definition (containerDefinitions[0].*)",
			`["api","shop/api:1",[{"name":"DB_PASSWORD","value":"fixture-p1"},{"name":"LOG_LEVEL","value":"info"}],256]`,
			[]string{"fixture-p1"}, []string{`"info"`, `"DB_PASSWORD"`, "shop/api:1"}},
		{"name/value array under an unexpected key",
			`{"x":{"vars":[{"name":"OPAQUE","value":"fixture-p2"}]}}`, []string{"fixture-p2"}, []string{`"OPAQUE"`}},
		{"Kubernetes pod env",
			`{"items":[{"spec":{"containers":[{"name":"web","env":[{"name":"API_KEY","value":"fixture-p3"},{"name":"PORT","value":"8080"},{"name":"REF","valueFrom":{"secretKeyRef":{"name":"s","key":"k"}}}]}]}}]}`,
			[]string{"fixture-p3"}, []string{`"8080"`, `"secretKeyRef"`, `"web"`}},
		{"Variables map without its Environment parent",
			`{"Variables":{"TOKEN":"fixture-p4","STAGE":"dev"}}`, []string{"fixture-p4"}, []string{`"dev"`}},
		{"lower-case environment map",
			`{"environment":{"OPAQUE":"fixture-p5"}}`, []string{"fixture-p5"}, nil},
		{"Lambda Environment with Error kept",
			`{"Environment":{"Variables":{"X":"fixture-p6"},"Error":{"ErrorCode":"KMS","Message":"kms denied"}}}`,
			[]string{"fixture-p6"}, []string{"kms denied"}},
		{"last-applied-configuration annotation",
			`{"metadata":{"annotations":{"kubectl.kubernetes.io/last-applied-configuration":"{\"env\":[{\"name\":\"X\",\"value\":\"fixture-p7\"}]}"}}}`,
			[]string{"fixture-p7"}, nil},
	}
	for _, c := range cases {
		t.Run(c.name, func(t *testing.T) {
			out, err := RedactEnvValues(c.in)
			if err != nil {
				t.Fatal(err)
			}
			for _, l := range c.leak {
				if strings.Contains(out, l) {
					t.Errorf("leaked %s:\n%s", l, out)
				}
			}
			for _, k := range c.keep {
				if !strings.Contains(out, k) {
					t.Errorf("lost %s:\n%s", k, out)
				}
			}
		})
	}
}

// SEC-05 (audit 2026-12-14): kubectl_read always runs in the application's namespace, returns
// workload YAML/JSON as redacted JSON and redacts env values in describe text.
func TestScopeKubectl(t *testing.T) {
	cases := []struct {
		in     string
		want   string
		asJSON bool
	}{
		{"get pods -o wide", "get pods -o wide -n default", false},
		{"get pods -o yaml", "get pods -o json -n default", true},
		{"get deploy/api --output=yaml", "get deploy/api -o json -n default", true},
		{"get pod/api-1 -ojson", "get pod/api-1 -o json -n default", true},
		{"get svc -o yaml", "get svc -o yaml -n default", false},
		{"describe pod api-1", "describe pod api-1 -n default", false},
		{"logs deployment/api --tail=10", "logs deployment/api --tail=10 -n default", false},
	}
	for _, c := range cases {
		if err := ReadOnlyKubectl(strings.Fields(c.in)); err != nil {
			t.Fatalf("%q: %v", c.in, err)
		}
		got, asJSON := scopeKubectl(strings.Fields(c.in))
		if strings.Join(got, " ") != c.want || asJSON != c.asJSON {
			t.Errorf("%q: got %q json=%v, want %q json=%v", c.in, strings.Join(got, " "), asJSON, c.want, c.asJSON)
		}
	}
}

func TestRedactTextEnv(t *testing.T) {
	in := `Containers:
  web:
    Image:      shop/web:1
    Environment:
      DB_PASSWORD:  fixture-k1
      LOG_LEVEL:    info
      API_KEY:      <set to the key 'k' in secret 's'>  Optional: false
      OPAQUE:       fixture-k2
    Mounts:
      /data from vol (rw)
  sidecar:
    Environment:  <none>
Events:  <none>`
	out := RedactTextEnv(in)
	for _, l := range []string{"fixture-k1", "fixture-k2"} {
		if strings.Contains(out, l) {
			t.Errorf("leaked %s:\n%s", l, out)
		}
	}
	for _, k := range []string{"LOG_LEVEL:    info", "<set to the key 'k' in secret 's'>", "/data from vol (rw)", "Image:      shop/web:1", "DB_PASSWORD:  [REDACTED]"} {
		if !strings.Contains(out, k) {
			t.Errorf("lost %q:\n%s", k, out)
		}
	}
	if plain := "NAME READY\napi 1/1\n"; RedactTextEnv(plain) != plain {
		t.Error("text without an Environment section must be unchanged")
	}
}

func TestKubectlReadToolScopesAndRedacts(t *testing.T) {
	h := newHarness(t, "dev", rollback, true)
	h.tr.Spec.Target.Runtime = "kubernetes"
	h.tr.Exec.Kubeconfig = "/tmp/kubeconfig-test"
	h.cli.rules = append([][2]string{
		{"kubectl --kubeconfig /tmp/kubeconfig-test get pods -o json -n default",
			`{"items":[{"spec":{"containers":[{"name":"web","env":[{"name":"DB_PASSWORD","value":"fixture-k9"}]}]}}]}`},
		{"kubectl --kubeconfig /tmp/kubeconfig-test describe pod web-1 -n default",
			"    Environment:\n      DB_PASSWORD:  fixture-k10\n"},
	}, h.cli.rules...)
	var kr agent.Tool
	for _, tl := range h.tr.Tools() {
		if tl.Name() == "kubectl_read" {
			kr = tl
		}
	}
	if kr == nil {
		t.Fatal("kubectl_read tool missing")
	}
	for _, c := range []string{"get pods -o yaml", "describe pod web-1"} {
		out, err := kr.Run(context.Background(), map[string]string{"command": c})
		if err != nil || strings.Contains(out, "fixture-k") || !strings.Contains(out, "[REDACTED]") {
			t.Fatalf("%q: %v\n%s", c, err, out)
		}
	}
	if _, err := kr.Run(context.Background(), map[string]string{"command": "get pods -n kube-system"}); err == nil {
		t.Fatal("another namespace must be refused")
	}
}
