//go:build moto

// Integration test against a local moto server (no AWS account, no credentials):
//
//	docker run --rm -d -p 127.0.0.1:5000:5000 motoserver/moto
//	MOTO_ENDPOINT=http://127.0.0.1:5000 go test -tags moto -run Moto ./internal/alerts
//
// It seeds CloudWatch alarms with the real aws CLI and reads them back through CloudWatch.Alarms
// (the same CLI calls infra-pilot watch makes). It is skipped when MOTO_ENDPOINT is unset and
// refuses any endpoint that is not on the loopback interface.

package alerts

import (
	"context"
	"net"
	"net/url"
	"os"
	"path/filepath"
	"testing"
	"time"

	"infra-pilot/internal/execx"
)

// motoEnv returns the environment of every CLI call: the moto endpoint, dummy credentials and
// empty config files, so no profile, real credential or real endpoint can be used.
func motoEnv(t *testing.T) []string {
	t.Helper()
	endpoint := os.Getenv("MOTO_ENDPOINT")
	if endpoint == "" {
		t.Skip("MOTO_ENDPOINT is not set (start motoserver/moto on 127.0.0.1 and set it)")
	}
	u, err := url.Parse(endpoint)
	if err != nil || u.Scheme != "http" || net.ParseIP(u.Hostname()) == nil || !net.ParseIP(u.Hostname()).IsLoopback() {
		t.Fatalf("MOTO_ENDPOINT %q must be http://127.0.0.1:<port>: this test never talks to AWS", endpoint)
	}
	empty := filepath.Join(t.TempDir(), "empty")
	if err := os.WriteFile(empty, nil, 0o600); err != nil {
		t.Fatal(err)
	}
	env := map[string]string{
		"AWS_ENDPOINT_URL": endpoint, "AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
		"AWS_SESSION_TOKEN": "testing", "AWS_DEFAULT_REGION": "us-east-1", "AWS_REGION": "us-east-1",
		"AWS_CONFIG_FILE": empty, "AWS_SHARED_CREDENTIALS_FILE": empty, "AWS_EC2_METADATA_DISABLED": "true",
		"AWS_PAGER": "",
	}
	t.Setenv("AWS_PROFILE", "") // restored after the test
	os.Unsetenv("AWS_PROFILE")
	var out []string
	for k, v := range env {
		t.Setenv(k, v) // the process environment too: nothing can fall back to a real profile
		out = append(out, k+"="+v)
	}
	if got := os.Getenv("AWS_ENDPOINT_URL"); got != endpoint {
		t.Fatalf("AWS_ENDPOINT_URL is %q, want the moto endpoint", got)
	}
	return out
}

func TestMotoAlarmsThroughCLI(t *testing.T) {
	env := motoEnv(t)
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Minute)
	defer cancel()
	seed := func(args ...string) {
		t.Helper()
		if _, err := execx.AWS(ctx, execx.AWSCmd{Region: "us-east-1", Env: env, Timeout: time.Minute}, args...); err != nil {
			t.Fatalf("seeding moto: aws %v: %v", args, err)
		}
	}
	alarm := func(name, app string) {
		seed("cloudwatch", "put-metric-alarm", "--alarm-name", name, "--alarm-description", "5xx from the web service",
			"--namespace", "AWS/ECS", "--metric-name", "CPUUtilization", "--dimensions", "Name=ClusterName,Value=shop", "Name=ServiceName,Value=web",
			"--statistic", "Maximum", "--period", "60", "--evaluation-periods", "1", "--threshold", "90",
			"--comparison-operator", "GreaterThanThreshold", "--tags", "Key=app,Value="+app, "Key=service,Value=web")
	}
	alarm("shop-web-cpu", "shop")
	alarm("shop-staging-web-cpu", "shop-staging") // same prefix, another deployment: not ours
	alarm("other-web-cpu", "other")
	seed("cloudwatch", "set-alarm-state", "--alarm-name", "shop-web-cpu", "--state-value", "ALARM", "--state-reason", "Threshold Crossed: 1 datapoint (97.0) > 90")

	cw := &CloudWatch{App: "shop", Region: "us-east-1", Env: env, Attempts: 1}
	got, err := cw.Alarms(ctx)
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 1 {
		t.Fatalf("want only shop-web-cpu, got %+v", got)
	}
	a := got[0]
	if a.Name != "shop-web-cpu" || a.State != "ALARM" || a.Service != "web" || a.Metric != "CPUUtilization" || a.Namespace != "AWS/ECS" ||
		a.Threshold == nil || *a.Threshold != 90 || a.Comparison != "GreaterThanThreshold" || a.Description == "" {
		t.Fatalf("alarm read back wrong: %+v", a)
	}
}
