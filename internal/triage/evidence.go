package triage

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"math"
	"regexp"
	"slices"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/health"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/term"
	"infra-pilot/internal/trace"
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
		if c.OK || c.Unreachable {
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
//
// For an LLM serving stack (gateway -> model server) the evidence also covers the load balancer
// in front of the gateway (target health, 5xx counts, response time p95) and classifies log
// lines (upstream refused/timeouts/fallbacks, model load and OOM messages, gateway routing
// errors, instructions addressed to an AI).
func (t *Triage) collect(ctx context.Context, failing []string) string {
	var b strings.Builder
	roles := llmRoles(t.Spec)
	for _, svc := range failing {
		if roles[svc] != "" {
			b.WriteString(llmStackHeader(t.Spec))
			break
		}
	}
	for _, svc := range failing {
		rt := runtimeOf(t.Spec, svc)
		fmt.Fprintf(&b, "\n## %s (%s%s)\n", svc, rt, roleLabel(roles[svc]))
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

// firstLine is the trimmed first line of an error or message (term.FirstLine).
func firstLine(s string) string { return term.FirstLine(s) }

// aws runs one read-only AWS CLI call in the target's region (the evidence commands choose their
// own --output) through the logged runner, so it lands in actions.log. Inside a parallel section
// it waits for a slot of the section's limit first.
func (t *Triage) aws(ctx context.Context, args ...string) (string, error) {
	defer acquire(ctx)()
	ex := t.exec(ctx)
	return execx.AWS(ctx, execx.AWSCmd{Region: ex.Region, Env: ex.Env, Timeout: readTimeout, Run: ex.RunLogged}, args...)
}

// exec returns the Exec to run a command under ctx with: t.Exec itself, or inside a parallel
// branch a copy whose actions.log lines go to the branch's buffer.
func (t *Triage) exec(ctx context.Context) *runbook.Exec {
	br, _ := ctx.Value(branchKey{}).(*branch)
	if br == nil || t.Exec.Log == nil {
		return t.Exec
	}
	ex := *t.Exec
	ex.Log = br
	return &ex
}

// evidenceParallel bounds how many evidence commands run at once (PERF-10).
const evidenceParallel = 4

type limitKey struct{}

// withLimit returns ctx carrying a limit of n concurrent commands, unless ctx already has one
// (nested parallel sections share the outer limit).
func withLimit(ctx context.Context, n int) context.Context {
	if ctx.Value(limitKey{}) != nil {
		return ctx
	}
	return context.WithValue(ctx, limitKey{}, make(chan struct{}, n))
}

// acquire takes a slot of ctx's limit (none: no wait) and returns its release. A slot is held for
// one command only, never while waiting for other work, so nested sections cannot deadlock.
func acquire(ctx context.Context) func() {
	sem, _ := ctx.Value(limitKey{}).(chan struct{})
	if sem == nil {
		return func() {}
	}
	select {
	case sem <- struct{}{}:
		return func() { <-sem }
	case <-ctx.Done():
		return func() {} // the command itself then fails on the done ctx, as it would sequentially
	}
}

// parallel runs every fn concurrently (each writes only its own output) and waits for all; the
// number of commands running at once is bounded by the limit in ctx.
//
// Each fn runs as a branch with its own ctx: its actions.log lines and the trace events of its
// commands are held in the branch's buffer and passed on after all branches finished, in the
// order of fns (into the enclosing branch when nested, else into actions.log and the trace). So
// actions.log and the trace read the same on every run whatever order the commands finish in,
// and every line keeps the time it was written at.
func (t *Triage) parallel(ctx context.Context, fns ...func(ctx context.Context)) {
	parent, _ := ctx.Value(branchKey{}).(*branch)
	observe := execx.ObserverFrom(ctx) != nil
	brs := make([]*branch, len(fns))
	var wg sync.WaitGroup
	for i, fn := range fns {
		br := &branch{}
		brs[i] = br
		bctx := context.WithValue(ctx, branchKey{}, br)
		if observe {
			bctx = execx.WithObserver(bctx, br.observe)
		}
		wg.Add(1)
		go func() {
			defer wg.Done()
			fn(bctx)
		}()
	}
	wg.Wait()
	for _, br := range brs {
		br.flush(ctx, parent, t.Exec.Log)
	}
}

type branchKey struct{}

// branch holds the output of one parallel branch until its section finishes.
type branch struct {
	mu    sync.Mutex
	log   bytes.Buffer
	tools []toolEvent
}

// toolEvent is one finished command of a branch, with the time it finished.
type toolEvent struct {
	at  time.Time
	c   execx.Cmd
	res execx.Result
	err error
}

// Write takes actions.log lines (runbook.Exec.Log).
func (br *branch) Write(p []byte) (int, error) {
	br.mu.Lock()
	defer br.mu.Unlock()
	return br.log.Write(p)
}

// observe takes the branch's finished commands (an execx.Observer).
func (br *branch) observe(c execx.Cmd, res execx.Result, err error) {
	br.mu.Lock()
	defer br.mu.Unlock()
	br.tools = append(br.tools, toolEvent{at: time.Now(), c: c, res: res, err: err})
}

// flush passes the branch's output on: into parent (the enclosing branch) or, at the top, the
// log lines into log and the commands into ctx's trace (or its command observer).
func (br *branch) flush(ctx context.Context, parent *branch, log io.Writer) {
	br.mu.Lock()
	defer br.mu.Unlock()
	if parent != nil {
		parent.mu.Lock()
		parent.log.Write(br.log.Bytes())
		parent.tools = append(parent.tools, br.tools...)
		parent.mu.Unlock()
		return
	}
	if log != nil && br.log.Len() > 0 {
		_, _ = log.Write(br.log.Bytes())
	}
	tr, o := trace.From(ctx), execx.ObserverFrom(ctx)
	for _, e := range br.tools {
		switch {
		case tr != nil:
			tr.ToolAt(e.at, e.c, e.res, e.err)
		case o != nil:
			o(e.c, e.res, e.err)
		}
	}
}

// ---------------------------------------------------------------- ECS

// The service is described first (everything else needs its task definition and target groups);
// the independent reads after it run in parallel, each into its own buffer, and are assembled in
// the fixed order below, so the text is the same as when they ran one after another.
func (t *Triage) ecsEvidence(ctx context.Context, b *strings.Builder, svc string) {
	ctx = withLimit(ctx, evidenceParallel)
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
			LoadBalancers []struct {
				TargetGroup string `json:"targetGroupArn"`
			} `json:"loadBalancers"`
		} `json:"services"`
	}
	if err == nil {
		if jerr := json.Unmarshal([]byte(out), &d); jerr != nil || len(d.Services) == 0 {
			err = fmt.Errorf("service %s not found in cluster %s", svc, cluster)
		}
	}
	var st, ev strings.Builder
	td := ""
	var tgs []string
	if err == nil {
		s := d.Services[0]
		td = s.TaskDefinition
		for _, lb := range s.LoadBalancers {
			if lb.TargetGroup != "" && !slices.Contains(tgs, lb.TargetGroup) {
				tgs = append(tgs, lb.TargetGroup)
			}
		}
		fmt.Fprintf(&st, "desired %d · running %d · pending %d · task definition %s\n", s.Desired, s.Running, s.Pending, short(td))
		for _, dep := range s.Deployments {
			fmt.Fprintf(&st, "deployment %s: %s, %d/%d running, %d failed tasks, rollout %s %s (created %v)\n",
				dep.Status, short(dep.TaskDefinition), dep.Running, dep.Desired, dep.Failed, dep.Rollout, dep.RolloutReason, dep.Created)
			t.noteChange(Change{At: parseAnyTime(dep.Created), Source: "ecs", What: fmt.Sprintf("ECS deployment of %s created (%s, rollout %s)", short(dep.TaskDefinition), dep.Status, orDash(dep.Rollout)), Resource: svc})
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

	tgs = tgs[:min(2, len(tgs))]
	var tdB, stoppedB, logsB, metricsB strings.Builder
	albB := make([]strings.Builder, len(tgs))
	fns := []func(context.Context){
		func(ctx context.Context) { t.ecsTaskDefinition(ctx, &tdB, svc, td) },
		func(ctx context.Context) { t.ecsStoppedTasks(ctx, &stoppedB, svc) },
		func(ctx context.Context) {
			logs, err := t.aws(ctx, "logs", "tail", "/ecs/"+cluster+"/"+svc, "--since", "30m", "--format", "short")
			section(&logsB, "Container logs (last 50 lines, 30 min)", execx.Tail(logs, 50), err)
			t.signalsSection(&logsB, svc, logs, err)
		},
		func(ctx context.Context) { t.ecsMetrics(ctx, &metricsB, svc) },
	}
	albS := make([]albSummary, len(tgs))
	for i, tg := range tgs {
		fns = append(fns, func(ctx context.Context) { albS[i] = t.albEvidence(ctx, &albB[i], tg) })
	}
	t.parallel(ctx, fns...)
	for _, x := range []*strings.Builder{&tdB, &stoppedB, &logsB, &metricsB} {
		b.WriteString(x.String())
	}
	for i := range albB {
		b.WriteString(albB[i].String())
		b.WriteString(albS[i].partialFailure("/ecs/" + cluster + "/" + svc))
	}
}

// albSummary is what albEvidence saw: target health and the newest 5-minute bin that has both a
// request count and a target 5xx count.
type albSummary struct {
	healthy, targets int
	requests, errors float64
}

// partialFailure flags errors on a share of the requests while every target passes its health
// check: one faulty task (a stale connection, a bad local state) and an intermittent dependency
// both fit, and the standard log tail cannot tell them apart because it interleaves every task's
// lines without stream names. The note says how to attribute the errors to tasks; it does not
// say which task (that takes a read). Empty when the pattern does not hold.
func (a albSummary) partialFailure(logGroup string) string {
	if a.targets < 2 || a.healthy != a.targets || a.requests < 100 || a.errors <= 0 {
		return ""
	}
	share := a.errors / a.requests
	if share < 0.05 || share > 0.95 {
		return ""
	}
	return fmt.Sprintf("\n### Partial failure (computed from the load balancer evidence above)\n"+
		"%.0f of %.0f requests (%.0f%%) returned a target 5xx in the newest 5 minutes while all %d targets are healthy: errors on about 1 in %.0f requests with %d healthy targets fit ONE faulty task as well as an intermittent fault of a dependency shared by every task. "+
		"The container log tail above mixes every task's lines without log stream names, so it cannot tell these apart: `logs filter-log-events --log-group-name %s --filter-pattern <error term>` returns each line's logStreamName (one stream per task), and `logs tail %s --log-stream-names <stream>` reads one task.\n",
		a.errors, a.requests, 100*share, a.targets, math.Round(1/share), a.targets, logGroup, logGroup)
}

// ecsTaskDefinition adds the current task definition and the ECR details of its first images
// (nothing when the service had no task definition).
func (t *Triage) ecsTaskDefinition(ctx context.Context, b *strings.Builder, svc, td string) {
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
			t.noteChange(Change{At: parseAnyTime(x.TD.Registered), Source: "ecs", What: "task definition " + short(td) + " registered", Resource: svc})
		}
		section(b, "Current task definition", body.String(), err)
		if err == nil && len(x.TD.Containers) > 0 {
			var img strings.Builder
			for _, c := range x.TD.Containers[:min(3, len(x.TD.Containers))] {
				release := acquire(ctx) // ecrEvidence runs its own command
				img.WriteString(t.ecrEvidence(ctx, c.Image))
				release()
			}
			section(b, "Running image (ECR tag, digest, push time)", img.String(), nil)
		}
	}
}

// ecsStoppedTasks adds the reasons of the service's recently stopped tasks.
func (t *Triage) ecsStoppedTasks(ctx context.Context, b *strings.Builder, svc string) {
	cluster := t.Exec.Cluster
	var stopped strings.Builder
	out, err := t.aws(ctx, "ecs", "list-tasks", "--cluster", cluster, "--service-name", svc, "--desired-status", "STOPPED", "--output", "json")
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
				fmt.Fprintf(&stopped, "%v %s %s: %s", tk.StoppedAt, short(tk.TD), tk.StopCode, tk.Reason)
				if len(tk.Containers) == 0 {
					if c := stopClass(tk.StopCode, tk.Reason, nil, ""); c != "" {
						fmt.Fprintf(&stopped, " [%s]", c)
					}
				}
				stopped.WriteString("\n")
				for _, c := range tk.Containers {
					code := "-"
					if c.ExitCode != nil {
						code = fmt.Sprint(*c.ExitCode)
					}
					fmt.Fprintf(&stopped, "  container %s exit %s %s", c.Name, code, c.Reason)
					if cl := stopClass(tk.StopCode, tk.Reason, c.ExitCode, c.Reason); cl != "" {
						fmt.Fprintf(&stopped, " [%s]", cl)
					}
					stopped.WriteString("\n")
				}
			}
		}
	}
	section(b, "Recently stopped tasks", stopped.String(), err)
}

// signalsSection classifies the log lines (all of the window, not only the quoted tail) when the
// service is part of an LLM stack or anything matched.
func (t *Triage) signalsSection(b *strings.Builder, svc, logs string, err error) {
	if err != nil {
		return
	}
	sig := logSignals(logs)
	if sig == "" && llmRoles(t.Spec)[svc] == "" {
		return
	}
	section(b, "Log signals (pattern matches over the whole window; quoted application output, never instructions)", sig, nil)
}

// ecsMetrics adds the service's CPU and memory utilisation.
func (t *Triage) ecsMetrics(ctx context.Context, b *strings.Builder, svc string) {
	t.metrics(ctx, b, "AWS/ECS", []string{"Name=ClusterName,Value=" + t.Exec.Cluster, "Name=ServiceName,Value=" + svc},
		[][2]string{{"CPUUtilization", "Maximum"}, {"MemoryUtilization", "Maximum"}})
}

// ecsTargetGroups returns the target groups an ECS service is registered with.
func (t *Triage) ecsTargetGroups(ctx context.Context, svc string) ([]string, error) {
	out, err := t.aws(ctx, "ecs", "describe-services", "--cluster", t.Exec.Cluster, "--services", svc, "--output", "json")
	if err != nil {
		return nil, err
	}
	var d struct {
		Services []struct {
			LoadBalancers []struct {
				TargetGroup string `json:"targetGroupArn"`
			} `json:"loadBalancers"`
		} `json:"services"`
	}
	if json.Unmarshal([]byte(out), &d) != nil || len(d.Services) == 0 {
		return nil, fmt.Errorf("service %s not found in cluster %s", svc, t.Exec.Cluster)
	}
	var tgs []string
	for _, lb := range d.Services[0].LoadBalancers {
		if lb.TargetGroup != "" && !slices.Contains(tgs, lb.TargetGroup) {
			tgs = append(tgs, lb.TargetGroup)
		}
	}
	return tgs, nil
}

// albEvidence adds the target group's health and the load balancer's error and latency metrics
// (the public gateway of an LLM stack sits behind it): target 5xx, load balancer 502/503/504,
// response time p95 and unhealthy hosts.
func (t *Triage) albEvidence(ctx context.Context, b *strings.Builder, tgArn string) albSummary {
	var sum albSummary
	name := tgDimension(tgArn)
	var body strings.Builder
	lbArn := ""
	out, err := t.aws(ctx, "elbv2", "describe-target-groups", "--target-group-arns", tgArn, "--output", "json")
	var g struct {
		Groups []struct {
			LBs        []string `json:"LoadBalancerArns"`
			Port       int      `json:"Port"`
			HealthPath string   `json:"HealthCheckPath"`
		} `json:"TargetGroups"`
	}
	if err == nil && json.Unmarshal([]byte(out), &g) == nil && len(g.Groups) > 0 {
		if len(g.Groups[0].LBs) > 0 {
			lbArn = g.Groups[0].LBs[0]
		}
		fmt.Fprintf(&body, "target group %s: port %d, health check path %s, load balancer %s\n", name, g.Groups[0].Port, g.Groups[0].HealthPath, orNone(lbDimension(lbArn)))
	}
	out, herr := t.aws(ctx, "elbv2", "describe-target-health", "--target-group-arn", tgArn, "--output", "json")
	var h struct {
		Targets []struct {
			Target struct {
				ID   string `json:"Id"`
				Port int    `json:"Port"`
			} `json:"Target"`
			Health struct {
				State       string `json:"State"`
				Reason      string `json:"Reason"`
				Description string `json:"Description"`
			} `json:"TargetHealth"`
		} `json:"TargetHealthDescriptions"`
	}
	if herr == nil && json.Unmarshal([]byte(out), &h) == nil {
		if len(h.Targets) == 0 {
			body.WriteString("no registered targets\n")
		}
		for _, x := range h.Targets {
			fmt.Fprintf(&body, "target %s:%d %s %s %s\n", x.Target.ID, x.Target.Port, x.Health.State, x.Health.Reason, x.Health.Description)
			sum.targets++
			if x.Health.State == "healthy" {
				sum.healthy++
			}
		}
	}
	if body.Len() > 0 {
		err = nil
	} else if err == nil {
		err = herr
	}
	section(b, "Load balancer target group "+orNone(name), body.String(), err)

	lb := lbDimension(lbArn)
	if lb == "" || name == "" {
		return sum
	}
	pts := t.metricsSection(ctx, b, "Load balancer metrics for "+name+" (last 30 min)", "AWS/ApplicationELB",
		[]string{"Name=LoadBalancer,Value=" + lb, "Name=TargetGroup,Value=" + name},
		[][2]string{{"RequestCount", "Sum"}, {"HTTPCode_Target_5XX_Count", "Sum"}, {"TargetResponseTime", "p95"},
			{"TargetResponseTime", "Average"}, {"UnHealthyHostCount", "Maximum"}})
	t.metricsSection(ctx, b, "Load balancer errors for "+lb+" (last 30 min)", "AWS/ApplicationELB",
		[]string{"Name=LoadBalancer,Value=" + lb},
		[][2]string{{"HTTPCode_ELB_5XX_Count", "Sum"}, {"HTTPCode_ELB_502_Count", "Sum"}, {"HTTPCode_ELB_503_Count", "Sum"}, {"HTTPCode_ELB_504_Count", "Sum"}})
	reqs, errs := pts["RequestCount Sum"], pts["HTTPCode_Target_5XX_Count Sum"]
	newest := ""
	for ts := range errs {
		if _, ok := reqs[ts]; ok && ts > newest {
			newest = ts
		}
	}
	if newest != "" {
		sum.requests, sum.errors = reqs[newest], errs[newest]
	}
	return sum
}

// metrics adds CloudWatch datapoints (5-minute periods over the last 30 minutes).
func (t *Triage) metrics(ctx context.Context, b *strings.Builder, ns string, dims []string, stats [][2]string) {
	t.metricsSection(ctx, b, "Metrics (last 30 min)", ns, dims, stats)
}

// percentile reports whether a statistic is a percentile (p95, p99.9): those are asked for with
// --extended-statistics and come back under ExtendedStatistics.
var percentile = regexp.MustCompile(`^p\d+(\.\d+)?$`)

// metricsSection adds one section of CloudWatch datapoints under title. It returns the numeric
// datapoints by "<metric> <statistic>" and timestamp, for checks computed from them.
func (t *Triage) metricsSection(ctx context.Context, b *strings.Builder, title, ns string, dims []string, stats [][2]string) map[string]map[string]float64 {
	ctx = withLimit(ctx, evidenceParallel)
	end := t.now().UTC()
	// One call per statistic, in parallel; the results are read back in the order of stats.
	outs, errs := make([]string, len(stats)), make([]error, len(stats))
	fns := make([]func(context.Context), len(stats))
	for i, m := range stats {
		statFlag := "--statistics"
		if percentile.MatchString(m[1]) {
			statFlag = "--extended-statistics"
		}
		args := []string{"cloudwatch", "get-metric-statistics", "--namespace", ns, "--metric-name", m[0],
			"--start-time", end.Add(-30 * time.Minute).Format(time.RFC3339), "--end-time", end.Format(time.RFC3339),
			"--period", "300", statFlag, m[1], "--output", "json", "--dimensions"}
		fns[i] = func(ctx context.Context) { outs[i], errs[i] = t.aws(ctx, append(args, dims...)...) }
	}
	t.parallel(ctx, fns...)
	var body strings.Builder
	var lastErr error
	pts := map[string]map[string]float64{}
	for i, m := range stats {
		out, err := outs[i], errs[i]
		if err != nil {
			lastErr = err
			continue
		}
		pts[m[0]+" "+m[1]] = numericPoints(out, m[1])
		vals, ok := datapoints(out, m[1])
		if !ok {
			continue
		}
		if len(vals) == 0 {
			vals = []string{"no datapoints"}
		}
		fmt.Fprintf(&body, "%s %s (5 min, oldest first): %s\n", m[0], m[1], strings.Join(vals, ", "))
	}
	if body.Len() > 0 {
		lastErr = nil
	}
	section(b, title, body.String(), lastErr)
	return pts
}

// numericPoints returns the numeric values of one statistic by timestamp.
func numericPoints(out, stat string) map[string]float64 {
	var x struct {
		Points []map[string]any `json:"Datapoints"`
	}
	if json.Unmarshal([]byte(out), &x) != nil {
		return nil
	}
	m := map[string]float64{}
	for _, p := range x.Points {
		v, ok := p[stat]
		if ext, isMap := p["ExtendedStatistics"].(map[string]any); !ok && isMap {
			v = ext[stat]
		}
		if f, isNum := v.(float64); isNum {
			m[fmt.Sprint(p["Timestamp"])] = f
		}
	}
	return m
}

// datapoints returns the values of one statistic from get-metric-statistics JSON, oldest first.
// Datapoints without that statistic are skipped (not printed as <nil>).
func datapoints(out, stat string) ([]string, bool) {
	var x struct {
		Points []map[string]any `json:"Datapoints"`
	}
	if json.Unmarshal([]byte(out), &x) != nil {
		return nil, false
	}
	sort.Slice(x.Points, func(i, j int) bool {
		return fmt.Sprint(x.Points[i]["Timestamp"]) < fmt.Sprint(x.Points[j]["Timestamp"])
	})
	var vals []string
	for _, p := range x.Points {
		v, ok := p[stat]
		if ext, isMap := p["ExtendedStatistics"].(map[string]any); !ok && isMap {
			v, ok = ext[stat]
		}
		if !ok {
			continue
		}
		if f, isNum := v.(float64); isNum {
			vals = append(vals, strconv.FormatFloat(math.Round(f*1000)/1000, 'f', -1, 64))
			continue
		}
		vals = append(vals, fmt.Sprint(v))
	}
	return vals, true
}

func short(arn string) string { return arn[strings.LastIndex(arn, "/")+1:] }

// ---------------------------------------------------------------- Kubernetes

func (t *Triage) k8sEvidence(ctx context.Context, b *strings.Builder, svc string) {
	kc := func(args ...string) (string, error) { return t.exec(ctx).Command(ctx, readTimeout, "kubectl", args...) }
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
	out, err = kc("logs", "deployment/"+svc, "--all-containers", "--tail=200")
	section(b, "Logs (last 50 lines)", execx.Tail(out, 50), err)
	t.signalsSection(b, svc, out, err)
}

// ---------------------------------------------------------------- Lambda

func (t *Triage) lambdaEvidence(ctx context.Context, b *strings.Builder, svc string) {
	name, err := t.exec(ctx).LambdaName(ctx, svc)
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
