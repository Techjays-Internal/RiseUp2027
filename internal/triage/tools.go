package triage

import (
	"context"
	"errors"
	"fmt"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/agent"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/remediate"
)

// The investigation tools. Every one of them is read-only, and the two that take a free command
// enforce an allowlist in code (ReadOnlyAWS, ReadOnlyKubectl), so the model cannot change the
// deployment or read secret values whatever it asks for. Changes only ever happen through an
// approved runbook, after the investigation.

// Tools returns the investigation tools for this deployment.
func (t *Triage) Tools() []agent.Tool {
	var services []string
	for _, sv := range t.Spec.Services {
		services = append(services, sv.Name)
	}
	tools := []agent.Tool{
		&tool{name: "check_health",
			desc: "Re-run the deployment's health and route checks now (the same checks as after a deploy) and return one line per check: OK/FAIL, service, running count, URL and detail.",
			run: func(ctx context.Context, _ map[string]string) (string, error) {
				var b strings.Builder
				for _, c := range t.Check(ctx, 0) {
					mark := "OK"
					if c.Skipped {
						mark = "SKIP"
					} else if !c.OK {
						mark = "FAIL"
					}
					fmt.Fprintf(&b, "%s %s running=%s url=%s %s\n", mark, c.Service, c.Running, c.URL, c.Detail)
				}
				return b.String(), nil
			}},
		&tool{name: "service_spec",
			desc:   "Show what deploy.yaml says about one service: runtime, image or build, port, public, health path, CPU, memory, replicas, command, environment variable names, secret names and mounted files. Use it to compare the intended configuration with what is running.",
			params: []agent.Param{{Name: "service", Description: "the service name from deploy.yaml", Required: true, Enum: services}},
			run: func(_ context.Context, a map[string]string) (string, error) {
				return t.serviceSpec(a["service"])
			}},
		&tool{name: "service_evidence",
			desc:   "Collect the standard read-only evidence for one service: on ECS the service state, deployments, events, task definition limits, stopped tasks with exit codes, last 50 log lines and CPU/memory metrics; on Kubernetes the deployment, rollout history, events, pods and logs; on Lambda the configuration, logs and error/throttle/duration metrics.",
			params: []agent.Param{{Name: "service", Description: "the service name from deploy.yaml", Required: true, Enum: services}},
			run: func(ctx context.Context, a map[string]string) (string, error) {
				return t.collect(ctx, []string{a["service"]}), nil
			}},
	}
	if t.Spec.Target.Cloud == "aws" {
		tools = append(tools, &tool{name: "aws_read",
			desc: "Run one read-only AWS CLI command against the deployment's account and region, without the leading `aws`, for example `ecs describe-services --cluster <cluster> --services web` or `logs filter-log-events --log-group-name /ecs/<cluster>/web --filter-pattern ERROR`. " +
				"Allowed services: " + strings.Join(sortedKeys(awsServices), ", ") + ". Allowed operations: describe-*, list-*, get-* (except ones that return secret values, object or item data, or credentials), filter-log-events and logs tail. No --profile, --endpoint-url, --region or file:// arguments. Arguments are split on spaces (no quoting). The ECS cluster is " + orNone(t.Exec.Cluster) + ".",
			params: []agent.Param{{Name: "command", Description: "the AWS CLI command without `aws`", Required: true}},
			run: func(ctx context.Context, a map[string]string) (string, error) {
				args := strings.Fields(a["command"])
				if err := ReadOnlyAWS(args); err != nil {
					return "", err
				}
				return t.aws(ctx, args...)
			}})
	}
	if usesK8s(t) {
		tools = append(tools, &tool{name: "kubectl_read",
			desc:   "Run one read-only kubectl command in the deployment's cluster and namespace, without the leading `kubectl`, for example `get pods -o wide`, `describe pod <name>`, `logs deployment/web --tail=100 --previous` or `get events --sort-by=.lastTimestamp`. Allowed verbs: get, describe, logs, top, events, rollout status, rollout history. Secrets cannot be read. Arguments are split on spaces.",
			params: []agent.Param{{Name: "command", Description: "the kubectl command without `kubectl`", Required: true}},
			run: func(ctx context.Context, a map[string]string) (string, error) {
				args := strings.Fields(a["command"])
				if err := ReadOnlyKubectl(args); err != nil {
					return "", err
				}
				return t.Exec.Command(ctx, readTimeout, "kubectl", args...)
			}})
	}
	return tools
}

// tool adapts a function to agent.Tool; every result is redacted before the model sees it.
type tool struct {
	name, desc string
	params     []agent.Param
	run        func(ctx context.Context, a map[string]string) (string, error)
}

func (t *tool) Name() string          { return t.name }
func (t *tool) Description() string   { return t.desc }
func (t *tool) Params() []agent.Param { return t.params }
func (t *tool) Run(ctx context.Context, a map[string]string) (string, error) {
	ctx, cancel := context.WithTimeout(ctx, 2*time.Minute)
	defer cancel()
	out, err := t.run(ctx, a)
	if err != nil {
		if errors.Is(err, execx.ErrTimeout) || errors.Is(err, context.DeadlineExceeded) {
			return "", fmt.Errorf("%s timed out. Hint: narrow the request (fewer resources, a shorter time range)", t.name)
		}
		return "", errors.New(remediate.Redact(firstLine(err.Error())) + toolHint(err))
	}
	if strings.TrimSpace(out) == "" {
		out = "(no output)"
	}
	return remediate.Redact(out), nil
}

func toolHint(err error) string {
	m := strings.ToLower(err.Error())
	switch {
	case strings.Contains(m, "not found") || strings.Contains(m, "resourcenotfound") || strings.Contains(m, "does not exist"):
		return ". Hint: check the name with a list-* or get command first"
	case strings.Contains(m, "accessdenied") || strings.Contains(m, "forbidden"):
		return ". Hint: this identity cannot read that resource; use another source of evidence"
	case strings.Contains(m, "invalid") || strings.Contains(m, "usage") || strings.Contains(m, "unknown"):
		return ". Hint: the command or its arguments are wrong; check the operation name and required flags"
	}
	return ""
}

// ---------------------------------------------------------------- read-only allowlists

var awsServices = map[string]bool{
	"ecs": true, "logs": true, "cloudwatch": true, "elbv2": true, "lambda": true, "ec2": true, "rds": true,
	"elasticache": true, "ecr": true, "apigatewayv2": true, "cloudfront": true, "sqs": true, "sns": true,
	"dynamodb": true, "eks": true, "servicediscovery": true, "autoscaling": true, "application-autoscaling": true,
}

// awsDenied are read operations that would return secret values, application data or credentials.
var awsDenied = map[string]bool{
	"get-secret-value": true, "get-parameter": true, "get-parameters": true, "get-parameters-by-path": true,
	"get-item": true, "batch-get-item": true, "get-object": true, "get-function": true, // presigned code URL
	"get-login-password": true, "get-authorization-token": true, "get-password-data": true,
	"get-records": true, "get-shard-iterator": true, "get-console-screenshot": true,
}

var awsDeniedFlags = map[string]bool{"--profile": true, "--endpoint-url": true, "--region": true, "--cli-input-json": true, "--cli-input-yaml": true}

// ReadOnlyAWS returns nil when args (without the leading `aws`) are an allowed read-only call.
func ReadOnlyAWS(args []string) error {
	if len(args) < 2 {
		return errors.New("give a service and an operation, for example `ecs describe-services --cluster c --services web`")
	}
	svc, op := args[0], args[1]
	if !awsServices[svc] {
		return fmt.Errorf("service %q is not allowed (allowed: %s)", svc, strings.Join(sortedKeys(awsServices), ", "))
	}
	if awsDenied[op] {
		return fmt.Errorf("operation %s %s is not allowed: it can return secret values, application data or credentials", svc, op)
	}
	readOp := strings.HasPrefix(op, "describe-") || strings.HasPrefix(op, "list-") || strings.HasPrefix(op, "get-") ||
		(svc == "logs" && (op == "filter-log-events" || op == "tail"))
	if !readOp {
		return fmt.Errorf("operation %s %s is not read-only: only describe-*, list-*, get-*, logs filter-log-events and logs tail are allowed", svc, op)
	}
	for _, a := range args[2:] {
		flag, _, _ := strings.Cut(a, "=")
		if awsDeniedFlags[flag] {
			return fmt.Errorf("flag %s is not allowed (the account, endpoint and region are fixed by infra-pilot)", flag)
		}
		if strings.Contains(a, "file://") || strings.Contains(a, "fileb://") {
			return errors.New("file:// arguments are not allowed")
		}
	}
	return nil
}

var kubectlVerbs = map[string]bool{"get": true, "describe": true, "logs": true, "top": true, "events": true, "rollout": true}

var kubectlDeniedFlags = map[string]bool{"--kubeconfig": true, "--context": true, "--cluster": true, "--server": true, "-s": true,
	"--token": true, "--as": true, "--as-group": true, "--user": true, "--raw": true}

// ReadOnlyKubectl returns nil when args (without the leading `kubectl`) are an allowed read-only call.
func ReadOnlyKubectl(args []string) error {
	if len(args) == 0 {
		return errors.New("give a verb, for example `get pods -o wide`")
	}
	verb := args[0]
	if !kubectlVerbs[verb] {
		return fmt.Errorf("verb %q is not allowed (allowed: get, describe, logs, top, events, rollout status, rollout history)", verb)
	}
	if verb == "rollout" && (len(args) < 2 || (args[1] != "status" && args[1] != "history")) {
		return errors.New("only `rollout status` and `rollout history` are allowed")
	}
	for _, a := range args[1:] {
		flag, _, _ := strings.Cut(a, "=")
		if kubectlDeniedFlags[flag] {
			return fmt.Errorf("flag %s is not allowed (the cluster and identity are fixed by infra-pilot)", flag)
		}
		l := strings.ToLower(a)
		if (verb == "get" || verb == "describe") && (l == "secret" || l == "secrets" || strings.HasPrefix(l, "secret/") ||
			strings.HasPrefix(l, "secrets/") || strings.Contains(l, ",secret") || strings.HasPrefix(l, "secret,") || strings.HasPrefix(l, "secrets,") || l == "all") {
			return errors.New("secrets cannot be read (and `all` would include them); name the resource kinds you need")
		}
	}
	return nil
}

// ---------------------------------------------------------------- helpers

func (t *Triage) serviceSpec(name string) (string, error) {
	for _, sv := range t.Spec.Services {
		if sv.Name != name {
			continue
		}
		var b strings.Builder
		fmt.Fprintf(&b, "service %s: runtime %s, port %d, public %v, health path %q\n", sv.Name, t.Spec.EffectiveRuntime(sv), sv.Port, sv.Public, sv.HealthPath)
		fmt.Fprintf(&b, "cpu %d, memory %d MiB, replicas %d\n", sv.CPU, sv.Memory, sv.Replicas)
		switch {
		case sv.Image != "":
			fmt.Fprintf(&b, "image %s\n", sv.Image)
		case sv.Build != nil:
			fmt.Fprintf(&b, "built from %s (dockerfile %q, generated %v)\n", sv.Build.Context, sv.Build.Dockerfile, sv.Build.Generate)
		}
		if len(sv.Command) > 0 {
			fmt.Fprintf(&b, "command %s\n", strings.Join(sv.Command, " "))
		}
		var env, sec []string
		for _, e := range sv.Env {
			env = append(env, e.Name)
		}
		for _, e := range sv.SecretEnv {
			sec = append(sec, e.Name+" <- "+e.Value)
		}
		fmt.Fprintf(&b, "env names: %s\nsecret env (references, not values): %s\n", orNone(strings.Join(env, ", ")), orNone(strings.Join(sec, ", ")))
		for _, f := range sv.Files {
			fmt.Fprintf(&b, "mounted file %s from %s\n", f.Path, f.Source)
		}
		return b.String(), nil
	}
	return "", fmt.Errorf("no service %q in deploy.yaml", name)
}

func usesK8s(t *Triage) bool {
	for _, sv := range t.Spec.Services {
		if t.Spec.EffectiveRuntime(sv) == "kubernetes" {
			return true
		}
	}
	return false
}

func sortedKeys(m map[string]bool) []string {
	var k []string
	for x := range m {
		k = append(k, x)
	}
	sort.Strings(k)
	return k
}

func orNone(s string) string {
	if strings.TrimSpace(s) == "" {
		return "(none)"
	}
	return s
}
