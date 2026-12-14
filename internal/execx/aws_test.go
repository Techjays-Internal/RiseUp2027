package execx

import (
	"context"
	"errors"
	"slices"
	"testing"
	"time"
)

func TestAWSArgs(t *testing.T) {
	in := make([]string, 2, 8) // spare capacity: Args must not write into it
	copy(in, []string{"ecs", "list-tasks"})
	if got := (AWSCmd{Region: "eu-west-1"}).Args(in...); !slices.Equal(got, []string{"ecs", "list-tasks", "--region", "eu-west-1"}) {
		t.Fatalf("plain: %q", got)
	}
	got := AWSCmd{Region: "eu-west-1", JSON: true}.Args(in...)
	if !slices.Equal(got, []string{"ecs", "list-tasks", "--region", "eu-west-1", "--output", "json"}) {
		t.Fatalf("json: %q", got)
	}
	if in[:3][2] != "" {
		t.Fatal("Args wrote into the caller's slice")
	}
}

func TestAWSRunsOnceWithCallerPolicy(t *testing.T) {
	var got []Cmd
	a := AWSCmd{Region: "us-east-1", Env: []string{"A=1"}, Timeout: 90 * time.Second, JSON: true,
		Run: func(_ context.Context, c Cmd) (Result, error) {
			got = append(got, c)
			return Result{Stdout: `{"n":3}`}, nil
		}}
	var v struct{ N int }
	if err := AWSJSON(context.Background(), a, &v, "ecs", "describe-services"); err != nil || v.N != 3 {
		t.Fatalf("decode: %v %+v", err, v)
	}
	if len(got) != 1 || got[0].Name != "aws" || got[0].Timeout != 90*time.Second || !slices.Equal(got[0].Env, []string{"A=1"}) ||
		!slices.Equal(got[0].Args, []string{"ecs", "describe-services", "--region", "us-east-1", "--output", "json"}) {
		t.Fatalf("command: %+v", got)
	}
	if err := AWSJSON(context.Background(), a, nil, "ecs", "update-service"); err != nil {
		t.Fatalf("nil target must not decode: %v", err)
	}
	if out, err := AWS(context.Background(), a, "x"); err != nil || out != `{"n":3}` {
		t.Fatalf("AWS: %q %v", out, err)
	}
}

func TestAWSRetries(t *testing.T) {
	boom := errors.New("throttled")
	var calls int
	var slept []time.Duration
	a := AWSCmd{Attempts: 3, Backoff: time.Second,
		Sleep: func(_ context.Context, d time.Duration) error { slept = append(slept, d); return nil },
		Run: func(context.Context, Cmd) (Result, error) {
			calls++
			if calls < 3 {
				return Result{Stdout: "partial"}, boom
			}
			return Result{Stdout: "{}"}, nil
		}}
	if err := AWSJSON(context.Background(), a, &struct{}{}, "cloudwatch", "describe-alarms"); err != nil {
		t.Fatal(err)
	}
	if calls != 3 || !slices.Equal(slept, []time.Duration{time.Second, 2 * time.Second}) {
		t.Fatalf("calls %d, backoff %v", calls, slept)
	}

	// Every attempt fails: the last error is returned, with no sleep after the last attempt.
	calls, slept = 0, nil
	a.Run = func(context.Context, Cmd) (Result, error) { calls++; return Result{}, boom }
	if err := AWSJSON(context.Background(), a, &struct{}{}, "x"); !errors.Is(err, boom) || calls != 3 || len(slept) != 2 {
		t.Fatalf("err %v, calls %d, sleeps %d", err, calls, len(slept))
	}

	// A failing sleep (ctx done during backoff) ends the retries with its error.
	calls = 0
	stop := errors.New("stopped")
	a.Sleep = func(context.Context, time.Duration) error { return stop }
	if err := AWSJSON(context.Background(), a, nil, "x"); !errors.Is(err, stop) || calls != 1 {
		t.Fatalf("err %v, calls %d", err, calls)
	}

	// A done ctx is not retried.
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	calls = 0
	if _, err := AWS(ctx, a, "x"); !errors.Is(err, boom) || calls != 1 {
		t.Fatalf("done ctx: err %v, calls %d", err, calls)
	}

	// No Attempts: one try.
	calls = 0
	if _, err := AWS(context.Background(), AWSCmd{Run: a.Run}, "x"); err == nil || calls != 1 {
		t.Fatalf("default attempts: calls %d", calls)
	}
}

func TestSleepCtx(t *testing.T) {
	if err := sleepCtx(context.Background(), time.Millisecond); err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	cancel()
	if err := sleepCtx(ctx, time.Hour); !errors.Is(err, context.Canceled) {
		t.Fatal(err)
	}
}
