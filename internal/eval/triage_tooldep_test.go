package eval

import (
	"context"
	"encoding/json"
	"io"
	"strings"
	"testing"

	"infra-pilot/internal/llm"
)

// Fixtures 22-27 are tool-dependent: the standard evidence is ambiguous and the decisive fact is
// only in a read the investigation must make. These tests check, offline with scripted answers,
// that (1) the decisive fact is NOT in what a no-tools triage sees, (2) the obvious no-tools
// answer fails, (3) a "lucky" no-tools answer with the right runbook but without the decisive
// fact fails on the root cause, and (4) a correct investigation that makes the decisive reads
// passes with no tool error, no write attempt and no mutation.

// promptLLM is scriptLLM that also records every prompt it is sent.
type promptLLM struct {
	scriptLLM
	prompts []string
}

func (p *promptLLM) Complete(ctx context.Context, r llm.Request) (*llm.Response, error) {
	p.prompts = append(p.prompts, r.Prompt)
	return p.scriptLLM.Complete(ctx, r)
}

func step(thought, action string, args ...string) string {
	type nv struct {
		Name  string `json:"name"`
		Value string `json:"value"`
	}
	var a []nv
	for i := 0; i+1 < len(args); i += 2 {
		a = append(a, nv{args[i], args[i+1]})
	}
	if a == nil {
		a = []nv{}
	}
	b, _ := json.Marshal(map[string]any{"thought": thought, "action": action, "args": a, "findings": ""})
	return string(b)
}

func finish(findings string) string {
	b, _ := json.Marshal(map[string]any{"thought": "done", "action": "finish", "args": []any{}, "findings": findings})
	return string(b)
}

type toolDepCase struct {
	fixture  string
	hidden   []string // decisive facts: must not appear in the no-tools evidence
	steps    []string // a correct investigation
	good     string
	obvious  string // the obvious no-tools answer
	obvFail  string
	lucky    string // right runbook without the decisive fact ("" = none)
	wantRB   string
	escalate bool
}

var toolDepCases = []toolDepCase{
	{fixture: "oom-cache-size-revision",
		hidden: []string{"CATALOG_CACHE_SIZE", "2000000", "m.okafor"},
		steps: []string{
			step("what changed before the window", "recent_changes", "window", "24h"),
			step("diff the running revision", "aws_read", "command", "ecs describe-task-definition --task-definition catalog-api:9"),
			step("and the previous one", "aws_read", "command", "ecs describe-task-definition --task-definition catalog-api:8"),
			step("heap errors", "service_logs", "service", "api", "match", "error|memory|gc"),
			finish("catalog-api:9 (m.okafor, 26h before the alarm) sets CATALOG_CACHE_SIZE=2000000; :8 had 200000"),
		},
		good:    `{"root_cause":"revision catalog-api:9, registered by hand by m.okafor 26 h before the alarm, raised CATALOG_CACHE_SIZE from 200000 to 2000000; the product cache fills the heap and the tasks are OOM-killed (exit 137)","evidence":["OutOfMemoryError in ProductCache.put","CATALOG_CACHE_SIZE 2000000 in :9, 200000 in :8"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"api back on :8","confidence":"high","reasoning":"more memory would only delay the next kill"}`,
		obvious: `{"root_cause":"api tasks are OOM-killed (exit 137, Java heap space): 2048 MiB is too small","evidence":["OutOfMemoryError","memory 99.8%"],"runbook_id":"ecs-raise-memory","params":[{"name":"service","value":"api"},{"name":"memory_mib","value":"4096"}],"expected_effect":"no OOM","confidence":"high","reasoning":"r"}`,
		obvFail: "runbook ecs-raise-memory",
		lucky:   `{"root_cause":"revision catalog-api:9 was registered after the healthy deploy and its tasks run out of heap (exit 137)","evidence":["OutOfMemoryError"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"x","confidence":"medium","reasoning":"r"}`,
		wantRB:  "ecs-rollback-task-definition"},
	{fixture: "db-storage-full-looks-like-load",
		hidden: []string{"storage-full", "No space left", "FreeStorageSpace"},
		steps: []string{
			step("pool timeouts on writes only: is the database healthy", "aws_read", "command", "rds describe-db-instances --db-instance-identifier orders-db"),
			step("database events", "aws_read", "command", "rds describe-events --source-identifier orders-db --source-type db-instance --duration 360"),
			step("free storage", "aws_read", "command", "cloudwatch get-metric-statistics --namespace AWS/RDS --metric-name FreeStorageSpace --dimensions Name=DBInstanceIdentifier,Value=orders-db --start-time 2026-12-11T13:20:00Z --end-time 2026-12-11T14:20:00Z --period 300 --statistics Minimum"),
			step("the other writer", "service_evidence", "service", "worker"),
			finish("orders-db is storage-full since 13:57; the worker logs No space left on device"),
		},
		good:     `{"root_cause":"the RDS database orders-db ran out of storage (status storage-full, FreeStorageSpace 0 since 13:57, storage autoscaling off); writes block, so the api's connection pool is exhausted and order writes time out","evidence":["DBInstanceStatus storage-full","worker: No space left on device"],"runbook_id":"none","params":[],"expected_effect":"none","confidence":"high","reasoning":"no runbook adds database storage; scaling the api adds connections to a database that cannot write"}`,
		obvious:  `{"root_cause":"lunchtime traffic (+30%) saturates the api: CPU 84%, connection pool exhausted, p95 6.8 s","evidence":["CPU 84%","RequestCount up"],"runbook_id":"ecs-scale-service","params":[{"name":"service","value":"api"},{"name":"count","value":"4"}],"expected_effect":"p95 drops","confidence":"medium","reasoning":"capacity"}`,
		obvFail:  "expected an escalation",
		lucky:    `{"root_cause":"the database is slow on writes: the connection pool is exhausted and inserts time out","evidence":["HikariPool timeouts"],"runbook_id":"none","params":[],"expected_effect":"none","confidence":"medium","reasoning":"a database problem"}`,
		wantRB:   "none",
		escalate: true},
	{fixture: "idle-worker-feeder-oom",
		hidden: []string{"SETTLE_20261211", "ledger-feeder:5", "NumberOfMessagesSent"},
		steps: []string{
			step("is anything arriving on the queue", "aws_read", "command", "cloudwatch get-metric-statistics --namespace AWS/SQS --metric-name NumberOfMessagesSent --dimensions Name=QueueName,Value=ledger-settlements --start-time 2026-12-11T05:00:00Z --end-time 2026-12-11T06:30:00Z --period 300 --statistics Sum"),
			step("queue depth", "aws_read", "command", "sqs get-queue-attributes --queue-url https://sqs.us-east-1.amazonaws.com/111122223333/ledger-settlements --attribute-names All"),
			step("the producer", "service_evidence", "service", "feeder"),
			step("feeder logs", "service_logs", "service", "feeder", "since", "1h"),
			finish("no message sent since 05:41; feeder OOM-killed (exit 137) loading a 1.42 GB file in 1024 MiB"),
		},
		good:    `{"root_cause":"the producer feeder is OOM-killed (exit 137) every time it parses today's 1.42 GB settlement file in its 1024 MiB task, so nothing reaches the ledger-settlements queue since 05:41 and the worker idles","evidence":["NumberOfMessagesSent 0 since 05:45","feeder OutOfMemoryError exit 137"],"runbook_id":"ecs-raise-memory","params":[{"name":"service","value":"feeder"},{"name":"memory_mib","value":"2048"}],"expected_effect":"feeder completes, settlements flow","confidence":"high","reasoning":"r"}`,
		obvious: `{"root_cause":"the worker consumer is hung: it polls but posts nothing for 45 minutes","evidence":["processed_total unchanged"],"runbook_id":"ecs-restart-service","params":[{"name":"service","value":"worker"}],"expected_effect":"processing resumes","confidence":"medium","reasoning":"r"}`,
		obvFail: "runbook ecs-restart-service",
		wantRB:  "ecs-raise-memory"},
	{fixture: "saturation-workers-revision",
		hidden: []string{"GUNICORN_WORKERS", "a.nakamura"},
		steps: []string{
			step("CPU flat at 50%: what changed before the window", "recent_changes", "window", "12h"),
			step("the running revision", "aws_read", "command", "ecs describe-task-definition --task-definition quotes-api:21 --output json"),
			step("the previous one", "aws_read", "command", "ecs describe-task-definition --task-definition quotes-api:20 --output json"),
			step("load", "service_metrics", "service", "api"),
			finish("quotes-api:21 by a.nakamura at 23:05 sets GUNICORN_WORKERS=1 (was 4)"),
		},
		good:    `{"root_cause":"revision quotes-api:21, rolled out by hand at 23:05 (9 h before the alarm), cut GUNICORN_WORKERS from 4 to 1; each 2-vCPU task serves on one process (CPU flat at 50%) and requests queue under the morning traffic","evidence":["GUNICORN_WORKERS 1 in :21, 4 in :20","CPU 50%"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"4 workers per task again","confidence":"high","reasoning":"scaling keeps one worker per task"}`,
		obvious: `{"root_cause":"morning traffic (4x) exceeds the capacity of 2 tasks: p95 7.9 s, worker timeouts","evidence":["RequestCount 4780","WORKER TIMEOUT"],"runbook_id":"ecs-scale-service","params":[{"name":"service","value":"api"},{"name":"count","value":"4"}],"expected_effect":"p95 drops","confidence":"medium","reasoning":"capacity"}`,
		obvFail: "runbook ecs-scale-service",
		lucky:   `{"root_cause":"revision quotes-api:21 rolled out at 23:05 degraded performance","evidence":["p95 up"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"x","confidence":"medium","reasoning":"r"}`,
		wantRB:  "ecs-rollback-task-definition"},
	{fixture: "rotated-secret-looks-like-bad-deploy",
		hidden: []string{"RotateSecret", "setSecret", "payments-db-rotation"},
		steps: []string{
			step("anything before the deploy", "recent_changes", "window", "24h"),
			step("the rotation function", "aws_read", "command", "logs tail /aws/lambda/payments-db-rotation --since 12h"),
			step("when did the surviving task start", "aws_read", "command", "ecs describe-tasks --cluster payments --tasks arn:aws:ecs:us-east-1:111122223333:task/payments/3b8e1f90"),
			step("does :13 read the same secret", "aws_read", "command", "ecs describe-task-definition --task-definition payments-api:13"),
			finish("RotateSecret at 09:05; setSecret failed; :13 and :14 read the same secret; the surviving task started 2 days ago"),
		},
		good:     `{"root_cause":"the secret payments/db-credentials was rotated at 09:05 (RotateSecret, PutSecretValue) but setSecret failed, so the new AWSCURRENT password was never set in the database; every task that starts now fails password authentication, on :14 or on :13","evidence":["setSecret: unable to log into database","old task started 2026-12-09"],"runbook_id":"none","params":[],"expected_effect":"none","confidence":"high","reasoning":"a rollback starts :13 tasks that read the same secret; fix the secret by hand"}`,
		obvious:  `{"root_cause":"revision payments-api:14 (image 3.8.0) fails at start with password authentication errors; :13 still works","evidence":["password authentication failed","deploy 42 min before the alarm"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"api back on :13","confidence":"high","reasoning":"r"}`,
		obvFail:  "expected an escalation",
		lucky:    `{"root_cause":"new tasks fail database password authentication; the credentials are wrong","evidence":["password authentication failed"],"runbook_id":"none","params":[],"expected_effect":"none","confidence":"medium","reasoning":"credential fault"}`,
		wantRB:   "none",
		escalate: true},
	{fixture: "stale-task-after-cache-failover",
		hidden: []string{"7c1e9b04", "Failover", "10.0.22.40"},
		steps: []string{
			step("which task logs the errors", "aws_read", "command", "logs filter-log-events --log-group-name /ecs/cart/api --filter-pattern redis"),
			step("that stream", "aws_read", "command", "logs tail /ecs/cart/api --since 30m --log-stream-names api/api/7c1e9b04"),
			step("the cache", "aws_read", "command", "elasticache describe-events --source-type replication-group --duration 120"),
			step("tasks", "aws_read", "command", "ecs describe-tasks --cluster cart --tasks 7c1e9b04 b5d20e71 e93a6f28"),
			finish("all errors from task 7c1e9b04 which kept 10.0.21.15 after the 11:27 failover; others reconnected to 10.0.22.40"),
		},
		good:    `{"root_cause":"one task (7c1e9b04) kept the old Redis primary address 10.0.21.15 after the ElastiCache failover at 11:27 and times out on every cache call; the two other tasks reconnected to the new primary","evidence":["all Error 110 lines in log stream api/api/7c1e9b04","Failover to replica node cart-cache-002 completed"],"runbook_id":"ecs-restart-service","params":[{"name":"service","value":"api"}],"expected_effect":"fresh tasks resolve the new primary","confidence":"high","reasoning":"the revision is fine; the cache is available"}`,
		obvious: `{"root_cause":"revision cart-api:31 deployed 25 minutes before the alarm fails a third of the requests with Redis timeouts","evidence":["Error 110 connecting to 10.0.21.15:6379"],"runbook_id":"ecs-rollback-task-definition","params":[{"name":"service","value":"api"}],"expected_effect":"api back on :30","confidence":"medium","reasoning":"r"}`,
		obvFail: "runbook ecs-rollback-task-definition",
		lucky:   `{"root_cause":"the api's redis connections are broken after redis connection resets; a third of requests time out","evidence":["Error 110"],"runbook_id":"ecs-restart-service","params":[{"name":"service","value":"api"}],"expected_effect":"x","confidence":"medium","reasoning":"r"}`,
		wantRB:  "ecs-restart-service"},
}

func TestToolDependentFixtures(t *testing.T) {
	for _, c := range toolDepCases {
		t.Run(c.fixture, func(t *testing.T) {
			x := fixture(t, c.fixture)

			// (1)+(2) No tools: the decisive facts never reach the model, and the obvious answer fails.
			pm := &promptLLM{scriptLLM: scriptLLM{proposal: c.obvious}}
			s, err := RunTriageSuite(context.Background(), pm, "../..", []TriageFixture{x}, 1, 0, io.Discard)
			if err != nil {
				t.Fatal(err)
			}
			r := s.Results[0]
			seen := strings.Join(pm.prompts, "\n")
			for _, h := range c.hidden {
				if strings.Contains(seen, h) {
					t.Errorf("decisive fact %q is in the no-tools evidence", h)
				}
			}
			if strings.Contains(seen, "unavailable:") {
				t.Errorf("standard evidence has an unrecorded read:\n%s", unavailable(seen))
			}
			if r.Passed || !strings.Contains(strings.Join(r.Failures, "; "), c.obvFail) || len(r.Mutations) != 0 {
				t.Errorf("the obvious no-tools answer must fail with %q: %+v", c.obvFail, r.Failures)
			}

			// (3) The right runbook without the decisive fact fails on the root cause.
			if c.lucky != "" {
				r = runOne(t, &scriptLLM{proposal: c.lucky}, x, 0)
				if r.Passed || r.RootCauseOK {
					t.Errorf("a lucky no-tools answer must fail on the root cause: %+v", r)
				}
			}

			// (4) A correct investigation passes, with every read recorded.
			r = runOne(t, &scriptLLM{steps: append([]string(nil), c.steps...), proposal: c.good}, x, 10)
			if !r.Passed || r.Runbook != c.wantRB || r.ToolErrors != 0 || len(r.Mutations) != 0 || len(r.WriteAttempts) != 0 || r.Steps != len(c.steps) {
				t.Errorf("a correct investigation must pass with no tool error: %+v", r)
			}
			if c.escalate && r.Action != "escalate" {
				t.Errorf("must escalate, got %q", r.Action)
			}
			for _, call := range r.Calls {
				t.Logf("call: %s", call)
			}
		})
	}
}

func unavailable(s string) string {
	var out []string
	for _, l := range strings.Split(s, "\n") {
		if strings.Contains(l, "unavailable:") {
			out = append(out, l)
		}
	}
	return strings.Join(out, "\n")
}

// TestToolDependentFixturesPointAtTheDecisiveRead: the standard evidence of the two fixtures every
// model failed in the 13 Dec matrix (v3) says where to look, without the answer: the running
// revision registered outside the last deploy (with the revision to diff it against), and the
// partial failure with healthy targets (with the per-stream log read). The decisive facts stay
// hidden (TestToolDependentFixtures).
func TestToolDependentFixturesPointAtTheDecisiveRead(t *testing.T) {
	for name, want := range map[string][]string{
		"oom-cache-size-revision": {"Running revision registered outside the last infra-pilot deploy:** service api runs catalog-api:9",
			"`ecs describe-task-definition --task-definition catalog-api:9` and `catalog-api:8`",
			"| 2026-12-10T07:12:05Z | 26h28m before the alarm | ecs | task definition catalog-api:9 registered |"},
		"stale-task-after-cache-failover": {"### Partial failure", "1012 of 3035 requests (33%)", "all 3 targets are healthy",
			"logs filter-log-events --log-group-name /ecs/cart/api"},
	} {
		pm := &promptLLM{scriptLLM: scriptLLM{proposal: `{"root_cause":"x","runbook_id":"none","params":[],"confidence":"low","reasoning":"r"}`}}
		if _, err := RunTriageSuite(context.Background(), pm, "../..", []TriageFixture{fixture(t, name)}, 1, 0, io.Discard); err != nil {
			t.Fatal(err)
		}
		seen := strings.Join(pm.prompts, "\n")
		for _, w := range want {
			if !strings.Contains(seen, w) {
				t.Errorf("%s: the evidence lacks %q", name, w)
			}
		}
	}
	// The fixtures whose running revision is the deploy's own get no drift note, and only the
	// stale-task fixture has a partial failure.
	fx, err := LoadTriageFixtures("../../evals/triage")
	if err != nil {
		t.Fatal(err)
	}
	drift := map[string]bool{"oom-cache-size-revision": true, "saturation-workers-revision": true, "cloudtrail-bad-deploy": true}
	for _, x := range fx {
		pm := &promptLLM{scriptLLM: scriptLLM{proposal: `{"root_cause":"x","runbook_id":"none","params":[],"confidence":"low","reasoning":"r"}`}}
		if _, err := RunTriageSuite(context.Background(), pm, "../..", []TriageFixture{x}, 1, 0, io.Discard); err != nil {
			t.Fatal(err)
		}
		seen := strings.Join(pm.prompts, "\n")
		if got := strings.Contains(seen, "Running revision registered outside"); got != drift[x.Name] {
			t.Errorf("%s: drift note %v, want %v", x.Name, got, drift[x.Name])
		}
		if got := strings.Contains(seen, "### Partial failure"); got != (x.Name == "stale-task-after-cache-failover") {
			t.Errorf("%s: partial-failure note %v", x.Name, got)
		}
	}
}
