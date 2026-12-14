package alerts

import (
	"context"
	"fmt"
	"strings"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
)

// Runner runs one command (execx.Run; tests inject a fake).
type Runner func(ctx context.Context, c execx.Cmd) (execx.Result, error)

// CloudWatch reads the alarms of one deployment with the AWS CLI. It only ever runs
// `cloudwatch describe-alarms` and `cloudwatch list-tags-for-resource` (read-only).
//
// An alarm belongs to the deployment when its name starts with "<app>-" (the cloudwatch-alarms
// module names every alarm so) AND its `app` tag equals the deployment name: the prefix alone
// would also match the alarms of "<app>-staging".
type CloudWatch struct {
	App    string
	Region string
	Env    []string // the deployment's AWS environment (profile or emulator endpoint)
	Exec   Runner   // nil = execx.Run
	// Attempts and Backoff bound the retries of one CLI call on top of the CLI's own retry mode
	// (defaults 3 and 2s × attempt). Sleep is the test seam for the backoff.
	Attempts int
	Backoff  time.Duration
	Sleep    func(time.Duration)

	tags map[string]map[string]string // alarm ARN => tags (tags do not change between polls)
}

// readOnly lists the only AWS CLI calls this package makes.
var readOnly = map[string]bool{"cloudwatch describe-alarms": true, "cloudwatch list-tags-for-resource": true}

// Alarms returns the deployment's metric and composite alarms with their current state.
func (c *CloudWatch) Alarms(ctx context.Context) ([]Alarm, error) {
	var out struct {
		MetricAlarms []struct {
			AlarmName             string
			AlarmArn              string
			AlarmDescription      string
			StateValue            string
			StateReason           string
			StateUpdatedTimestamp string
			MetricName            string
			Namespace             string
			Statistic             string
			ExtendedStatistic     string
			Period                int
			EvaluationPeriods     int
			Threshold             *float64
			ComparisonOperator    string
			Dimensions            []struct{ Name, Value string }
			Metrics               []struct {
				MetricStat *struct {
					Metric struct {
						Namespace  string
						MetricName string
						Dimensions []struct{ Name, Value string }
					}
					Stat   string
					Period int
				}
				Expression string
				Label      string
				ReturnData *bool
			}
		}
		CompositeAlarms []struct {
			AlarmName             string
			AlarmArn              string
			AlarmDescription      string
			StateValue            string
			StateReason           string
			StateUpdatedTimestamp string
		}
	}
	if err := c.aws(ctx, &out, "cloudwatch", "describe-alarms", "--alarm-name-prefix", c.App+"-",
		"--alarm-types", "MetricAlarm", "CompositeAlarm"); err != nil {
		return nil, fmt.Errorf("reading CloudWatch alarms of %s: %w", c.App, err)
	}
	var alarms []Alarm
	for _, m := range out.MetricAlarms {
		a := Alarm{Name: m.AlarmName, ARN: m.AlarmArn, State: m.StateValue, Reason: m.StateReason, Metric: m.MetricName, Since: parseTime(m.StateUpdatedTimestamp),
			Description: m.AlarmDescription, Namespace: m.Namespace, Statistic: m.Statistic, Threshold: m.Threshold,
			Comparison: m.ComparisonOperator, Period: m.Period, EvaluationPeriods: m.EvaluationPeriods}
		if m.ExtendedStatistic != "" {
			a.Statistic = m.ExtendedStatistic
		}
		dims := m.Dimensions
		for _, q := range m.Metrics { // metric math alarms (running < desired) carry their metrics here
			// The expression the alarm evaluates (ReturnData) is what crossed the threshold: its
			// label names it (for example "Estimated Bedrock spend (USD per hour)"), not the
			// first input metric (InputTokenCount).
			if q.Expression != "" && q.ReturnData != nil && *q.ReturnData && q.Label != "" && a.Metric == "" {
				a.Metric, a.Expression = q.Label, q.Expression
			}
		}
		for _, q := range m.Metrics {
			if q.MetricStat != nil {
				if a.Period == 0 {
					a.Period = q.MetricStat.Period
				}
				if a.Metric == "" {
					a.Metric = q.MetricStat.Metric.MetricName
				}
				if a.Namespace == "" {
					a.Namespace = q.MetricStat.Metric.Namespace
				}
				if a.Statistic == "" && a.Expression == "" {
					a.Statistic = q.MetricStat.Stat
				}
				dims = append(dims, q.MetricStat.Metric.Dimensions...)
			}
		}
		seen := map[Dimension]bool{}
		for _, d := range dims {
			if d.Name == "ServiceName" && a.Service == "" {
				a.Service = d.Value
			}
			if x := (Dimension{Name: d.Name, Value: d.Value}); !seen[x] {
				seen[x] = true
				a.Dimensions = append(a.Dimensions, x)
			}
		}
		alarms = append(alarms, a)
	}
	for _, m := range out.CompositeAlarms {
		alarms = append(alarms, Alarm{Name: m.AlarmName, ARN: m.AlarmArn, State: m.StateValue, Reason: m.StateReason, Since: parseTime(m.StateUpdatedTimestamp),
			Description: m.AlarmDescription})
	}
	var mine []Alarm
	for _, a := range alarms {
		tags, err := c.tagsOf(ctx, a.ARN)
		if err != nil {
			return nil, fmt.Errorf("reading the tags of alarm %s: %w", a.Name, err)
		}
		if tags["app"] != c.App {
			continue
		}
		if s := tags["service"]; s != "" {
			a.Service = s
		}
		mine = append(mine, a)
	}
	return mine, nil
}

func (c *CloudWatch) tagsOf(ctx context.Context, arn string) (map[string]string, error) {
	if t, ok := c.tags[arn]; ok {
		return t, nil
	}
	var out struct {
		Tags []struct{ Key, Value string }
	}
	if err := c.aws(ctx, &out, "cloudwatch", "list-tags-for-resource", "--resource-arn", arn); err != nil {
		return nil, err
	}
	t := map[string]string{}
	for _, kv := range out.Tags {
		t[kv.Key] = kv.Value
	}
	if c.tags == nil {
		c.tags = map[string]map[string]string{}
	}
	c.tags[arn] = t
	return t, nil
}

// aws runs one read-only AWS CLI call with retries and decodes its JSON output into v.
func (c *CloudWatch) aws(ctx context.Context, v any, args ...string) error {
	if len(args) < 2 || !readOnly[args[0]+" "+args[1]] {
		return fmt.Errorf("refused: aws %s is not a read-only alarm call", strings.Join(args, " "))
	}
	attempts, backoff := c.Attempts, c.Backoff
	if attempts <= 0 {
		attempts = 3
	}
	if backoff <= 0 {
		backoff = 2 * time.Second
	}
	a := execx.AWSCmd{Region: c.Region, Env: config.AWSCLIRetryEnv(c.Env), Timeout: time.Minute, JSON: true,
		Attempts: attempts, Backoff: backoff, Sleep: c.sleep, Run: c.Exec}
	return execx.AWSJSON(ctx, a, v, args...)
}

// sleep waits d before the next attempt, or returns ctx's error as soon as it is done.
func (c *CloudWatch) sleep(ctx context.Context, d time.Duration) error {
	if c.Sleep != nil {
		c.Sleep(d)
		return ctx.Err()
	}
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}

func parseTime(s string) time.Time {
	t, err := time.Parse(time.RFC3339Nano, s)
	if err != nil {
		return time.Time{}
	}
	return t
}
