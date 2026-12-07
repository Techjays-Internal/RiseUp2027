package alerts

import (
	"context"
	"encoding/json"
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
			StateValue            string
			StateReason           string
			StateUpdatedTimestamp string
			MetricName            string
			Namespace             string
			Dimensions            []struct{ Name, Value string }
			Metrics               []struct {
				MetricStat *struct {
					Metric struct {
						MetricName string
						Dimensions []struct{ Name, Value string }
					}
				}
			}
		}
		CompositeAlarms []struct {
			AlarmName             string
			AlarmArn              string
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
		a := Alarm{Name: m.AlarmName, ARN: m.AlarmArn, State: m.StateValue, Reason: m.StateReason, Metric: m.MetricName, Since: parseTime(m.StateUpdatedTimestamp)}
		dims := m.Dimensions
		for _, q := range m.Metrics { // metric math alarms (running < desired) carry their metrics here
			if q.MetricStat != nil {
				if a.Metric == "" {
					a.Metric = q.MetricStat.Metric.MetricName
				}
				dims = append(dims, q.MetricStat.Metric.Dimensions...)
			}
		}
		for _, d := range dims {
			if d.Name == "ServiceName" && a.Service == "" {
				a.Service = d.Value
			}
		}
		alarms = append(alarms, a)
	}
	for _, m := range out.CompositeAlarms {
		alarms = append(alarms, Alarm{Name: m.AlarmName, ARN: m.AlarmArn, State: m.StateValue, Reason: m.StateReason, Since: parseTime(m.StateUpdatedTimestamp)})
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
	run := c.Exec
	if run == nil {
		run = execx.Run
	}
	attempts, backoff := c.Attempts, c.Backoff
	if attempts <= 0 {
		attempts = 3
	}
	if backoff <= 0 {
		backoff = 2 * time.Second
	}
	cmd := execx.Cmd{Name: "aws", Args: append(append([]string(nil), args...), "--region", c.Region, "--output", "json"),
		Env: config.AWSCLIRetryEnv(c.Env), Timeout: time.Minute}
	var err error
	for i := 1; i <= attempts; i++ {
		var res execx.Result
		if res, err = run(ctx, cmd); err == nil {
			return json.Unmarshal([]byte(res.Stdout), v)
		}
		if ctx.Err() != nil || i == attempts {
			break
		}
		c.sleep(time.Duration(i) * backoff)
	}
	return err
}

func (c *CloudWatch) sleep(d time.Duration) {
	if c.Sleep != nil {
		c.Sleep(d)
		return
	}
	time.Sleep(d)
}

func parseTime(s string) time.Time {
	t, err := time.Parse(time.RFC3339Nano, s)
	if err != nil {
		return time.Time{}
	}
	return t
}
