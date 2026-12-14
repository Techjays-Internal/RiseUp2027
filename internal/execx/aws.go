package execx

import (
	"context"
	"encoding/json"
	"time"
)

// AWSCmd describes how one AWS CLI call is run. Every caller keeps its own policy (timeout,
// --output json, environment, retries, allow-list checks); this only builds and runs the command
// the same way everywhere (QUAL-04).
type AWSCmd struct {
	Region  string        // appended as --region <Region>
	Env     []string      // added to the current environment (callers add config.AWSCLIRetryEnv where wanted)
	Timeout time.Duration // per attempt
	JSON    bool          // append --output json after --region
	// Attempts is the number of tries (0 or 1: one). A failed try is retried after
	// attempt x Backoff unless ctx is done; the error of the last try is returned.
	Attempts int
	Backoff  time.Duration
	// Sleep waits between attempts (default: a timer that stops when ctx is done); a non-nil
	// error ends the retries and is returned.
	Sleep func(ctx context.Context, d time.Duration) error
	// Run runs the command (default Run): tests and recorders hook in here.
	Run func(ctx context.Context, c Cmd) (Result, error)
}

// Args returns args followed by --region <Region> and, with JSON, --output json. args is not
// modified.
func (a AWSCmd) Args(args ...string) []string {
	out := append(make([]string, 0, len(args)+4), args...)
	out = append(out, "--region", a.Region)
	if a.JSON {
		out = append(out, "--output", "json")
	}
	return out
}

// AWS runs the AWS CLI as a describes it and returns its stdout (also on error, as Run does).
func AWS(ctx context.Context, a AWSCmd, args ...string) (string, error) {
	res, err := AWSResult(ctx, a, args...)
	return res.Stdout, err
}

// AWSJSON runs the AWS CLI as a describes it and decodes its stdout into v (when v is non-nil and the
// call succeeded).
func AWSJSON(ctx context.Context, a AWSCmd, v any, args ...string) error {
	out, err := AWS(ctx, a, args...)
	if err != nil || v == nil {
		return err
	}
	return json.Unmarshal([]byte(out), v)
}

// AWSResult runs the AWS CLI as a describes it and returns the full result of the last attempt.
func AWSResult(ctx context.Context, a AWSCmd, args ...string) (Result, error) {
	run := a.Run
	if run == nil {
		run = Run
	}
	sleep := a.Sleep
	if sleep == nil {
		sleep = sleepCtx
	}
	cmd := Cmd{Name: "aws", Args: a.Args(args...), Env: a.Env, Timeout: a.Timeout}
	attempts := max(a.Attempts, 1)
	var (
		res Result
		err error
	)
	for i := 1; i <= attempts; i++ {
		if res, err = run(ctx, cmd); err == nil {
			return res, nil
		}
		if ctx.Err() != nil || i == attempts {
			break
		}
		if serr := sleep(ctx, time.Duration(i)*a.Backoff); serr != nil {
			return res, serr
		}
	}
	return res, err
}

// sleepCtx waits d, or returns ctx's error as soon as it is done.
func sleepCtx(ctx context.Context, d time.Duration) error {
	t := time.NewTimer(d)
	defer t.Stop()
	select {
	case <-ctx.Done():
		return ctx.Err()
	case <-t.C:
		return nil
	}
}
