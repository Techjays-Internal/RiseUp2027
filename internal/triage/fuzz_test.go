package triage

import (
	"encoding/json"
	"strings"
	"testing"
	"unicode/utf8"
)

// envShapes are the shapes in which CLI JSON output carries environment variables; %N is the
// JSON-encoded variable name, %V the JSON-encoded value.
var envShapes = []string{
	`{"taskDefinition":{"containerDefinitions":[{"name":"web","environment":[{"name":%N,"value":%V}]}]}}`,
	`{"tasks":[{"overrides":{"containerOverrides":[{"environment":[{"value":%V,"name":%N}]}]}}]}`,
	`{"FunctionName":"f","Environment":{"Variables":{%N:%V}}}`,
	`{"Functions":[{"Environment":{"Variables":{"A":"1",%N:%V},"Error":{"Message":"x"}}}]}`,
	`{"items":[{"spec":{"template":{"spec":{"containers":[{"env":[{"name":%N,"value":%V}]}]}}}}]}`,
	`[[{"name":%N,"value":%V}]]`,
	"last-applied", // the kubectl.kubernetes.io/last-applied-configuration annotation (built below)
}

// FuzzRedactEnvValues: the value of an environment variable whose name is not on the harmless
// list never survives RedactEnvValues, in any of the output shapes; RedactTextEnv does the same
// for kubectl describe text. Output that is not JSON is withheld, never passed through.
func FuzzRedactEnvValues(f *testing.F) {
	for i := range envShapes {
		for _, n := range []string{"DB_PASSWORD", "LLM_PRIMARY_ROUTE", "REDIS_URL", "API_TOKEN_URL", "SECRET", "PORT", "name", ""} {
			f.Add(uint8(i), n, "hunter2-value-xyz")
		}
	}
	f.Add(uint8(0), "A", "not json at all")
	f.Fuzz(func(t *testing.T, idx uint8, name, secret string) {
		if len(secret) < 6 || !utf8.ValidString(name) || !utf8.ValidString(secret) || strings.Contains(name, secret) ||
			strings.Contains(redacted, secret) || strings.ContainsAny(secret, "\\\"<>&") {
			t.Skip()
		}
		shape := envShapes[int(idx)%len(envShapes)]
		n, _ := json.Marshal(name)
		v, _ := json.Marshal(secret)
		in := shape
		if shape == "last-applied" { // the annotation is a JSON string holding JSON
			inner, _ := json.Marshal(`{"env":[{"name":"X","value":` + string(v) + `}]}`)
			in = `{"metadata":{"annotations":{"kubectl.kubernetes.io/last-applied-configuration":` + string(inner) + `}}}`
		} else {
			in = strings.ReplaceAll(strings.ReplaceAll(shape, "%N", string(n)), "%V", string(v))
		}
		if strings.Count(in, secret) != 1 {
			t.Skip()
		}
		out, err := RedactEnvValues(in)
		hidden := !envValueShown(name) || shape == "last-applied"
		if err == nil && hidden && strings.Contains(out, secret) {
			t.Fatalf("value of %q survived RedactEnvValues:\n%s", name, out)
		}
		if err != nil && strings.Contains(err.Error(), secret) {
			t.Fatalf("error carries the value: %v", err)
		}
		// Output that is more than one JSON document is not passed through either: the redactor
		// only sees the first.
		if out, err := RedactEnvValues("{}\n" + in); err == nil && hidden && strings.Contains(out, secret) {
			t.Fatalf("value of %q survived after a leading JSON document:\n%s", name, out)
		}

		// kubectl describe text
		if name == "" || strings.ContainsAny(name, " :\t\n\r") || strings.ContainsAny(secret, "\n\r") ||
			strings.HasPrefix(strings.TrimSpace(secret), "<set to the key") || strings.TrimSpace(secret) == "" {
			return
		}
		text := "Containers:\n  web:\n    Environment:\n      " + name + ":  " + secret + "\n    Mounts:  <none>\n"
		if strings.Count(text, secret) != 1 {
			return
		}
		if out := RedactTextEnv(text); !envValueShown(name) && strings.Contains(out, secret) {
			t.Fatalf("value of %q survived RedactTextEnv:\n%s", name, out)
		}
	})
}

// awsReadVerb reports whether op is one of the read-only operation forms ReadOnlyAWS documents.
func awsReadVerb(svc, op string) bool {
	return strings.HasPrefix(op, "describe-") || strings.HasPrefix(op, "list-") || strings.HasPrefix(op, "get-") ||
		(svc == "logs" && (op == "filter-log-events" || op == "tail")) || (svc == "cloudtrail" && op == "lookup-events")
}

// splitArgs turns fuzz input into argv: arguments separated by NUL (spaces stay inside one argument).
func splitArgs(s string) []string {
	if s == "" {
		return nil
	}
	return strings.Split(s, "\x00")
}

// FuzzReadOnlyAWS: any aws command the investigation may run names an allowed service, a
// read-only operation that is not on the deny list, no denied flag (nor an abbreviation of one)
// and no local file. No input panics.
func FuzzReadOnlyAWS(f *testing.F) {
	for _, s := range []string{
		"ecs\x00describe-services\x00--cluster\x00c\x00--services\x00web",
		"logs\x00tail\x00/ecs/x\x00--since\x0030m",
		"logs\x00tail\x00/ecs/x\x00-f",
		"secretsmanager\x00get-secret-value\x00--secret-id\x00x",
		"ssm\x00get-parameter\x00--name\x00x",
		"ecs\x00describe-task-definition\x00--task-definition\x00x\x00--output\x00text",
		"ecs\x00describe-task-definition\x00--task-definition\x00x\x00--query\x00containerDefinitions",
		"lambda\x00get-function-configuration\x00--function-name\x00f\x00--o=json",
		"cloudtrail\x00lookup-events\x00--query\x00" + CloudTrailQuery,
		"cloudtrail\x00lookup-events\x00--qu\x00x",
		"ecs\x00list-tasks\x00--prof\x00x",
		"ecs\x00list-tasks\x00--endpoint-url=http://x",
		"ecs\x00list-tasks\x00--cli-input-json\x00file:///etc/passwd",
		"ecs\x00update-service\x00--cluster\x00c",
		"ec2\x00describe-instance-attribute\x00--attribute\x00userData",
		"ecs",
		"",
	} {
		f.Add(s)
	}
	f.Fuzz(func(t *testing.T, s string) {
		args := splitArgs(s)
		if ReadOnlyAWS(args) != nil {
			return
		}
		svc, op := args[0], args[1]
		if !awsServices[svc] || awsDenied[op] || !awsReadVerb(svc, op) {
			t.Fatalf("accepted %q: not a read-only operation", args)
		}
		for _, a := range args[2:] {
			flag, _, _ := strings.Cut(a, "=")
			for d := range awsDeniedFlags {
				if flag == d || (len(flag) > 3 && strings.HasPrefix(flag, "--") && strings.HasPrefix(d, flag)) {
					t.Fatalf("accepted %q with denied flag %s", args, d)
				}
			}
			if strings.Contains(a, "file://") || strings.Contains(a, "fileb://") {
				t.Fatalf("accepted %q with a local file", args)
			}
		}
		if envOp(args) && envOpFlagsOK(args[2:]) != nil {
			t.Fatalf("accepted %q: environment output not kept to JSON without --query", args)
		}
		if svc == "cloudtrail" && op == "lookup-events" && !cloudTrailQueryOK(args[2:]) {
			t.Fatalf("accepted %q without the fixed projection", args)
		}
		_ = withCloudTrailQuery(args)
	})
}

// FuzzReadOnlyKubectl: any kubectl command the investigation may run has an allowed verb (rollout
// only as status or history), no denied flag, never names Secrets or ConfigMaps for get and
// describe, and no local template file. No input panics; scoping always pins the namespace.
func FuzzReadOnlyKubectl(f *testing.F) {
	for _, s := range []string{
		"get\x00pods\x00-o\x00wide",
		"get\x00deploy/web\x00-o\x00yaml",
		"get\x00pods\x00-ojsonpath={.items[*].spec.containers[*].env}",
		"get\x00secrets",
		"get\x00pods,secret.v1",
		"describe\x00cm/x",
		"logs\x00deploy/web\x00--tail=50",
		"logs\x00deploy/web\x00--follow",
		"rollout\x00restart\x00deploy/web",
		"rollout\x00history\x00deploy/web\x00-o\x00yaml",
		"get\x00pods\x00-nkube-system",
		"get\x00pods\x00--kubec=/tmp/k",
		"get\x00pods\x00-o\x00jsonpath-file=/etc/passwd",
		"exec\x00web\x00--\x00sh",
		"get\x00all",
		"",
	} {
		f.Add(s)
	}
	f.Fuzz(func(t *testing.T, s string) {
		args := splitArgs(s)
		if ReadOnlyKubectl(args) != nil {
			return
		}
		verb := args[0]
		if !kubectlVerbs[verb] || (verb == "rollout" && args[1] != "status" && args[1] != "history") {
			t.Fatalf("accepted %q: verb not allowed", args)
		}
		for _, a := range args[1:] {
			flag, _, _ := strings.Cut(a, "=")
			for d := range kubectlDeniedFlags {
				if flag == d || (len(flag) > 3 && strings.HasPrefix(flag, "--") && strings.HasPrefix(d, flag)) {
					t.Fatalf("accepted %q with denied flag %s", args, d)
				}
			}
			if l := strings.ToLower(a); strings.Contains(l, "jsonpath-file") || strings.Contains(l, "template-file") {
				t.Fatalf("accepted %q with a template file", args)
			}
			if !strings.HasPrefix(a, "-") && (verb == "get" || verb == "describe") && secretKind(a) {
				t.Fatalf("accepted %q naming secrets or configmaps", args)
			}
		}
		scoped, _ := scopeKubectl(args)
		if n := len(scoped); n < 2 || scoped[n-2] != "-n" || scoped[n-1] != appNamespace {
			t.Fatalf("scoped %q does not pin the namespace", scoped)
		}
	})
}

// TestRedactEnvValuesWithholdsTrailingData: found by FuzzRedactEnvValues. Only the first JSON
// document was read; when it needed no redaction the whole output, including a second document
// with environment values, was returned unchanged.
func TestRedactEnvValuesWithholdsTrailingData(t *testing.T) {
	for _, in := range []string{
		"{}\n" + `{"Environment":{"Variables":{"DB_PASSWORD":"hunter2-value"}}}`,
		`{"a":1} DB_PASSWORD=hunter2-value`,
	} {
		if out, err := RedactEnvValues(in); err == nil || strings.Contains(out, "hunter2") {
			t.Errorf("%q: got %q, %v; want withheld", in, out, err)
		}
	}
	if out, err := RedactEnvValues("{\"a\":1}\n\n"); err != nil || out != "{\"a\":1}\n\n" {
		t.Errorf("trailing whitespace: %q, %v", out, err)
	}
}
