package alerts

import (
	"context"
	"errors"
	"slices"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/execx"
)

const describeJSON = `{
  "MetricAlarms": [
    {"AlarmName": "shop-web-target-5xx", "AlarmArn": "arn:aws:cloudwatch:us-east-1:1:alarm:shop-web-target-5xx",
     "StateValue": "ALARM", "StateReason": "Threshold Crossed: 1 datapoint [42.0] was greater than the threshold (5.0).",
     "StateUpdatedTimestamp": "2026-12-06T10:15:00.123000+00:00", "MetricName": "HTTPCode_Target_5XX_Count",
     "Namespace": "AWS/ApplicationELB", "Dimensions": [{"Name": "LoadBalancer", "Value": "app/shop-web/1"}],
     "AlarmDescription": "web 5xx above 5 per minute", "Statistic": "Sum", "Period": 60, "EvaluationPeriods": 2,
     "Threshold": 5.0, "ComparisonOperator": "GreaterThanThreshold"},
    {"AlarmName": "shop-api-running-tasks", "AlarmArn": "arn:aws:cloudwatch:us-east-1:1:alarm:shop-api-running-tasks",
     "StateValue": "OK", "StateReason": "ok",
     "Metrics": [{"Id": "running", "MetricStat": {"Metric": {"MetricName": "RunningTaskCount",
       "Dimensions": [{"Name": "ClusterName", "Value": "shop"}, {"Name": "ServiceName", "Value": "api"}]}}},
       {"Id": "missing", "Expression": "desired - running"}]},
    {"AlarmName": "shop-gateway-bedrock-spend", "AlarmArn": "arn:aws:cloudwatch:us-east-1:1:alarm:shop-gateway-bedrock-spend",
     "StateValue": "ALARM", "Threshold": 0.19, "ComparisonOperator": "GreaterThanThreshold", "EvaluationPeriods": 5,
     "Metrics": [{"Id": "spend", "Expression": "(in0*3+out0*15)/1000000", "Label": "Estimated Bedrock spend (USD per hour)", "ReturnData": true},
       {"Id": "in0", "MetricStat": {"Metric": {"Namespace": "AWS/Bedrock", "MetricName": "InputTokenCount", "Dimensions": [{"Name": "ModelId", "Value": "m"}]}, "Period": 300, "Stat": "Sum"}, "ReturnData": false},
       {"Id": "out0", "MetricStat": {"Metric": {"Namespace": "AWS/Bedrock", "MetricName": "OutputTokenCount", "Dimensions": [{"Name": "ModelId", "Value": "m"}]}, "Period": 300, "Stat": "Sum"}, "ReturnData": false}]},
    {"AlarmName": "shop-staging-web-target-5xx", "AlarmArn": "arn:aws:cloudwatch:us-east-1:1:alarm:shop-staging-web-target-5xx",
     "StateValue": "ALARM", "MetricName": "HTTPCode_Target_5XX_Count"}
  ],
  "CompositeAlarms": []
}`

func fakeAWS(t *testing.T, calls *[][]string, fail map[string]int) Runner {
	return func(_ context.Context, c execx.Cmd) (execx.Result, error) {
		if c.Name != "aws" {
			t.Fatalf("unexpected command %s", c.Name)
		}
		*calls = append(*calls, c.Args)
		op := c.Args[0] + " " + c.Args[1]
		if fail[op] > 0 {
			fail[op]--
			return execx.Result{}, errors.New("Throttling: Rate exceeded")
		}
		switch op {
		case "cloudwatch describe-alarms":
			return execx.Result{Stdout: describeJSON}, nil
		case "cloudwatch list-tags-for-resource":
			arn := c.Args[slices.Index(c.Args, "--resource-arn")+1]
			switch {
			case strings.HasSuffix(arn, "shop-web-target-5xx") && !strings.Contains(arn, "staging"):
				return execx.Result{Stdout: `{"Tags":[{"Key":"app","Value":"shop"},{"Key":"service","Value":"web"}]}`}, nil
			case strings.HasSuffix(arn, "shop-gateway-bedrock-spend"):
				return execx.Result{Stdout: `{"Tags":[{"Key":"app","Value":"shop"},{"Key":"service","Value":"gateway"}]}`}, nil
			case strings.HasSuffix(arn, "shop-api-running-tasks"):
				return execx.Result{Stdout: `{"Tags":[{"Key":"app","Value":"shop"}]}`}, nil
			default:
				return execx.Result{Stdout: `{"Tags":[{"Key":"app","Value":"shop-staging"}]}`}, nil
			}
		}
		t.Fatalf("unexpected aws call %v", c.Args)
		return execx.Result{}, nil
	}
}

func TestCloudWatchReadsOnlyTheAppsAlarms(t *testing.T) {
	var calls [][]string
	var slept []time.Duration
	cw := &CloudWatch{App: "shop", Region: "us-east-1", Exec: fakeAWS(t, &calls, map[string]int{"cloudwatch describe-alarms": 2}),
		Sleep: func(d time.Duration) { slept = append(slept, d) }}
	alarms, err := cw.Alarms(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	if len(alarms) != 3 {
		t.Fatalf("the staging alarm (prefix match, other app tag) must be dropped: %+v", alarms)
	}
	web, api := alarms[0], alarms[1]
	if web.Name != "shop-web-target-5xx" || web.State != StateAlarm || web.Service != "web" || web.Metric != "HTTPCode_Target_5XX_Count" ||
		web.Since.IsZero() || !strings.Contains(web.Reason, "Threshold Crossed") {
		t.Fatalf("web alarm: %+v", web)
	}
	if web.Description != "web 5xx above 5 per minute" || web.Namespace != "AWS/ApplicationELB" || web.Statistic != "Sum" ||
		web.Threshold == nil || *web.Threshold != 5 || web.Comparison != "GreaterThanThreshold" || web.Period != 60 || web.EvaluationPeriods != 2 ||
		len(web.Dimensions) != 1 || web.Dimensions[0] != (Dimension{Name: "LoadBalancer", Value: "app/shop-web/1"}) {
		t.Fatalf("web alarm definition: %+v", web)
	}
	if api.Service != "api" || api.Metric != "RunningTaskCount" || api.State != StateOK {
		t.Fatalf("metric-math alarm takes its service from the ServiceName dimension: %+v", api)
	}
	if sp := alarms[2]; sp.Metric != "Estimated Bedrock spend (USD per hour)" || sp.Expression == "" || sp.Statistic != "" || sp.Namespace != "AWS/Bedrock" ||
		sp.Period != 300 || sp.Threshold == nil || *sp.Threshold != 0.19 || sp.Service != "gateway" {
		t.Fatalf("a metric math (spend) alarm is named by its evaluated expression, not its first token metric: %+v", sp)
	}
	if len(api.Dimensions) != 2 {
		t.Fatalf("metric-math alarm keeps its metric's dimensions: %+v", api.Dimensions)
	}
	if len(slept) != 2 || slept[0] != 2*time.Second || slept[1] != 4*time.Second {
		t.Fatalf("two retries with backoff expected: %v", slept)
	}
	want := []string{"cloudwatch", "describe-alarms", "--alarm-name-prefix", "shop-", "--alarm-types", "MetricAlarm", "CompositeAlarm", "--region", "us-east-1", "--output", "json"}
	if !slices.Equal(calls[0], want) {
		t.Fatalf("describe-alarms args: %v", calls[0])
	}
	for _, c := range calls {
		if !readOnly[c[0]+" "+c[1]] {
			t.Fatalf("non read-only call: %v", c)
		}
	}
	// Tags are cached: a second poll only describes the alarms again.
	n := len(calls)
	if _, err := cw.Alarms(context.Background()); err != nil {
		t.Fatal(err)
	}
	if len(calls) != n+1 {
		t.Fatalf("tags must be cached between polls: %d new calls", len(calls)-n)
	}
}

func TestCloudWatchGivesUpAfterRetriesAndRefusesWrites(t *testing.T) {
	var calls [][]string
	cw := &CloudWatch{App: "shop", Region: "us-east-1", Exec: fakeAWS(t, &calls, map[string]int{"cloudwatch describe-alarms": 9}),
		Sleep: func(time.Duration) {}}
	if _, err := cw.Alarms(context.Background()); err == nil || !strings.Contains(err.Error(), "Rate exceeded") || len(calls) != 3 {
		t.Fatalf("want an error after 3 attempts: %v (%d calls)", err, len(calls))
	}
	var v any
	if err := cw.aws(context.Background(), &v, "cloudwatch", "set-alarm-state", "--alarm-name", "x"); err == nil || len(calls) != 3 {
		t.Fatalf("a write must be refused before running: %v", err)
	}
}

func TestCloudWatchBackoffHonoursContext(t *testing.T) {
	var calls [][]string
	cw := &CloudWatch{App: "shop", Region: "us-east-1", Backoff: time.Hour, // real sleep
		Exec: fakeAWS(t, &calls, map[string]int{"cloudwatch describe-alarms": 9})}
	ctx, cancel := context.WithTimeout(context.Background(), 100*time.Millisecond)
	defer cancel()
	start := time.Now()
	if _, err := cw.Alarms(ctx); !errors.Is(err, context.DeadlineExceeded) {
		t.Fatalf("want the context error, got %v", err)
	}
	if time.Since(start) > 3*time.Second || len(calls) != 1 {
		t.Fatalf("backoff ignored the context (%s, %d calls)", time.Since(start), len(calls))
	}
}
