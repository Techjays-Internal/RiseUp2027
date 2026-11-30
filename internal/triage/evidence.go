package triage

import (
	"context"
	"encoding/json"
	"fmt"
	"sort"
	"strings"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/health"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/spec"
)

// maxEvidence bounds what reaches the AI (and evidence.md): logs can be large.
const maxEvidence = 40000

const readTimeout = time.Minute

// failingServices returns the services behind failed checks (a failed route is attributed to the
// service expected to answer it and the public service it went through), sorted.
func failingServices(s *spec.Spec, checks []health.Check) []string {
	known := map[string]bool{}
	for _, sv := range s.Services {
		known[sv.Name] = true
	}
	seen := map[string]bool{}
	var out []string
	for _, c := range checks {
		if c.OK {
			continue
		}
		for _, n := range []string{c.Service, c.Via} {
			if known[n] && !seen[n] {
				seen[n] = true
				out = append(out, n)
			}
		}
	}
	sort.Strings(out)
	return out
}

// collect gathers read-only evidence for each failing service: ECS events, deployments, stopped
// task reasons, task definition limits, logs and metrics; Kubernetes rollout state, events and
// logs; Lambda configuration, logs and metrics. Anything unavailable is said so, not hidden.
// The result is redacted before it is written or sent to the AI.
func (t *Triage) collect(ctx context.Context, failing []string) string {
	var b strings.Builder
	for _, svc := range failing {
		rt := runtimeOf(t.Spec, svc)
		fmt.Fprintf(&b, "\n## %s (%s)\n", svc, rt)
		switch {
		case rt == "serverless-container" && t.Spec.Target.Cloud == "aws":
			t.ecsEvidence(ctx, &b, svc)
		case rt == "kubernetes":
			t.k8sEvidence(ctx, &b, svc)
		case rt == "function" && t.Spec.Target.Cloud == "aws":
			t.lambdaEvidence(ctx, &b, svc)
		default:
			b.WriteString("No evidence collector for this runtime and cloud.\n")
		}
	}
	out := remediate.Redact(b.String())
	if len(out) > maxEvidence {
		out = out[:maxEvidence] + "\n… (evidence truncated)\n"
	}
	return out
}

func runtimeOf(s *spec.Spec, svc string) string {
	for _, sv := range s.Services {
		if sv.Name == svc {
			return s.EffectiveRuntime(sv)
		}
	}
	return ""
}

func section(b *strings.Builder, title, body string, err error) {
	fmt.Fprintf(b, "\n### %s\n", title)
	if err != nil {
		fmt.Fprintf(b, "unavailable: %s\n", firstLine(err.Error()))
		return
	}
	if strings.TrimSpace(body) == "" {
		body = "(none)"
	}
	b.WriteString(strings.TrimRight(body, "\n") + "\n")
}

func firstLine(s string) string { l, _, _ := strings.Cut(strings.TrimSpace(s), "\n"); return l }

func (t *Triage) aws(ctx context.Context, args ...string) (string, error) {
	return t.Exec.Command(ctx, readTimeout, "aws", append(args, "--region", t.Exec.Region)...)
}

// ---------------------------------------------------------------- ECS

func (t *Triage) ecsEvidence(ctx context.Context, b *strings.Builder, svc string) {
	cluster := t.Exec.Cluster
	out, err := t.aws(ctx, "ecs", "describe-services", "--cluster", cluster, "--services", svc, "--output", "json")
	var d struct {
		Services []struct {
			Desired        int    `json:"desiredCount"`
			Running        int    `json:"runningCount"`
			Pending        int    `json:"pendingCount"`
			TaskDefinition string `json:"taskDefinition"`
			Deployments    []struct {
				Status         string `json:"status"`
				TaskDefinition string `json:"taskDefinition"`
				Desired        int    `json:"desiredCount"`
				Running        int    `json:"runningCount"`
				Failed         int    `json:"failedTasks"`
				Rollout        string `json:"rolloutState"`
				RolloutReason  string `json:"rolloutStateReason"`
				Created        any    `json:"createdAt"`
			} `json:"deployments"`
			Events []struct {
				Created any    `json:"createdAt"`
				Message string `json:"message"`
			} `json:"events"`
		} `json:"services"`
	}
	if err == nil {
		if jerr := json.Unmarshal([]byte(out), &d); jerr != nil || len(d.Services) == 0 {
			err = fmt.Errorf("service %s not found in cluster %s", svc, cluster)
		}
	}
	var st, ev strings.Builder
	td := ""
	if err == nil {
		s := d.Services[0]
		td = s.TaskDefinition
		fmt.Fprintf(&st, "desired %d · running %d · pending %d · task definition %s\n", s.Desired, s.Running, s.Pending, short(td))
		for _, dep := range s.Deployments {
			fmt.Fprintf(&st, "deployment %s: %s, %d/%d running, %d failed tasks, rollout %s %s (created %v)\n",
				dep.Status, short(dep.TaskDefinition), dep.Running, dep.Desired, dep.Failed, dep.Rollout, dep.RolloutReason, dep.Created)
		}
		for i, e := range s.Events {
			if i == 10 {
				break
			}
			fmt.Fprintf(&ev, "%v %s\n", e.Created, e.Message)
		}
	}
	section(b, "Service state and deployments", st.String(), err)
	section(b, "Service events (newest first)", ev.String(), err)

	if td != "" {
		out, err := t.aws(ctx, "ecs", "describe-task-definition", "--task-definition", td, "--output", "json")
		var x struct {
			TD struct {
				CPU        string `json:"cpu"`
				Memory     string `json:"memory"`
				Registered any    `json:"registeredAt"`
				Containers []struct {
					Name   string `json:"name"`
					Image  string `json:"image"`
					Memory int    `json:"memory"`
					Res    int    `json:"memoryReservation"`
				} `json:"containerDefinitions"`
			} `json:"taskDefinition"`
		}
		var body strings.Builder
		if err == nil && json.Unmarshal([]byte(out), &x) == nil {
			fmt.Fprintf(&body, "%s: cpu %s, memory %s MiB, registered %v\n", short(td), x.TD.CPU, x.TD.Memory, x.TD.Registered)
			for _, c := range x.TD.Containers {
				fmt.Fprintf(&body, "container %s: image %s, hard memory limit %d MiB, reservation %d MiB\n", c.Name, c.Image, c.Memory, c.Res)
			}
		}
		section(b, "Current task definition", body.String(), err)
	}

	var stopped strings.Builder
	out, err = t.aws(ctx, "ecs", "list-tasks", "--cluster", cluster, "--service-name", svc, "--desired-status", "STOPPED", "--output", "json")
	var l struct {
		Arns []string `json:"taskArns"`
	}
	if err == nil && json.Unmarshal([]byte(out), &l) == nil && len(l.Arns) > 0 {
		arns := l.Arns[:min(5, len(l.Arns))]
		out, err = t.aws(ctx, append([]string{"ecs", "describe-tasks", "--cluster", cluster, "--output", "json", "--tasks"}, arns...)...)
		var x struct {
			Tasks []struct {
				TD         string `json:"taskDefinitionArn"`
				StopCode   string `json:"stopCode"`
				Reason     string `json:"stoppedReason"`
				StoppedAt  any    `json:"stoppedAt"`
				Containers []struct {
					Name     string `json:"name"`
					ExitCode *int   `json:"exitCode"`
					Reason   string `json:"reason"`
				} `json:"containers"`
			} `json:"tasks"`
		}
		if err == nil && json.Unmarshal([]byte(out), &x) == nil {
			for _, tk := range x.Tasks {
				fmt.Fprintf(&stopped, "%v %s %s: %s\n", tk.StoppedAt, short(tk.TD), tk.StopCode, tk.Reason)
				for _, c := range tk.Containers {
					code := "-"
					if c.ExitCode != nil {
						code = fmt.Sprint(*c.ExitCode)
					}
					fmt.Fprintf(&stopped, "  container %s exit %s %s\n", c.Name, code, c.Reason)
				}
			}
		}
	}
	section(b, "Recently stopped tasks", stopped.String(), err)

	logs, err := t.aws(ctx, "logs", "tail", "/ecs/"+cluster+"/"+svc, "--since", "30m", "--format", "short")
	section(b, "Container logs (last 50 lines, 30 min)", execx.Tail(logs, 50), err)

	t.metrics(ctx, b, "AWS/ECS", []string{"Name=ClusterName,Value=" + cluster, "Name=ServiceName,Value=" + svc},
		[][2]string{{"CPUUtilization", "Maximum"}, {"MemoryUtilization", "Maximum"}})
}

// metrics adds CloudWatch datapoints (5-minute periods over the last 30 minutes).
func (t *Triage) metrics(ctx context.Context, b *strings.Builder, ns string, dims []string, stats [][2]string) {
	end := t.now().UTC()
	var body strings.Builder
	var lastErr error
	for _, m := range stats {
		args := []string{"cloudwatch", "get-metric-statistics", "--namespace", ns, "--metric-name", m[0],
			"--start-time", end.Add(-30 * time.Minute).Format(time.RFC3339), "--end-time", end.Format(time.RFC3339),
			"--period", "300", "--statistics", m[1], "--output", "json", "--dimensions"}
		out, err := t.aws(ctx, append(args, dims...)...)
		if err != nil {
			lastErr = err
			continue
		}
		var x struct {
			Points []map[string]any `json:"Datapoints"`
		}
		if json.Unmarshal([]byte(out), &x) != nil {
			continue
		}
		sort.Slice(x.Points, func(i, j int) bool {
			return fmt.Sprint(x.Points[i]["Timestamp"]) < fmt.Sprint(x.Points[j]["Timestamp"])
		})
		var vals []string
		for _, p := range x.Points {
			vals = append(vals, fmt.Sprintf("%v", p[m[1]]))
		}
		if len(vals) == 0 {
			vals = []string{"no datapoints"}
		}
		fmt.Fprintf(&body, "%s %s (5 min, oldest first): %s\n", m[0], m[1], strings.Join(vals, ", "))
	}
	if body.Len() > 0 {
		lastErr = nil
	}
	section(b, "Metrics (last 30 min)", body.String(), lastErr)
}

func short(arn string) string { return arn[strings.LastIndex(arn, "/")+1:] }

// ---------------------------------------------------------------- Kubernetes

func (t *Triage) k8sEvidence(ctx context.Context, b *strings.Builder, svc string) {
	kc := func(args ...string) (string, error) { return t.Exec.Command(ctx, readTimeout, "kubectl", args...) }
	out, err := kc("get", "deployment/"+svc, "-o", "wide")
	section(b, "Deployment", out, err)
	out, err = kc("rollout", "history", "deployment/"+svc)
	section(b, "Rollout history", out, err)
	out, err = kc("describe", "deployment/"+svc)
	section(b, "Deployment description and events (tail)", execx.Tail(out, 30), err)
	out, err = kc("get", "pods", "-o", "wide")
	var pods []string
	for _, l := range strings.Split(out, "\n") {
		if strings.HasPrefix(l, "NAME") || strings.HasPrefix(l, svc+"-") {
			pods = append(pods, l)
		}
	}
	section(b, "Pods", strings.Join(pods, "\n"), err)
	out, err = kc("logs", "deployment/"+svc, "--all-containers", "--tail=50")
	section(b, "Logs (last 50 lines)", out, err)
}

// ---------------------------------------------------------------- Lambda

func (t *Triage) lambdaEvidence(ctx context.Context, b *strings.Builder, svc string) {
	name, err := t.Exec.LambdaName(ctx, svc)
	if err != nil {
		section(b, "Function", "", err)
		return
	}
	out, err := t.aws(ctx, "lambda", "get-function-configuration", "--function-name", name, "--output", "json")
	var c struct {
		Timeout, MemorySize                   int
		State, LastUpdateStatus, LastModified string
		Runtime                               string
	}
	body := ""
	if err == nil && json.Unmarshal([]byte(out), &c) == nil {
		body = fmt.Sprintf("%s: runtime %s, timeout %ds, memory %d MB, state %s, last update %s at %s\n", name, c.Runtime, c.Timeout, c.MemorySize, c.State, c.LastUpdateStatus, c.LastModified)
	}
	section(b, "Function configuration", body, err)
	logs, err := t.aws(ctx, "logs", "tail", "/aws/lambda/"+name, "--since", "30m", "--format", "short")
	section(b, "Logs (last 50 lines, 30 min)", execx.Tail(logs, 50), err)
	t.metrics(ctx, b, "AWS/Lambda", []string{"Name=FunctionName,Value=" + name},
		[][2]string{{"Errors", "Sum"}, {"Throttles", "Sum"}, {"Duration", "Maximum"}})
}
