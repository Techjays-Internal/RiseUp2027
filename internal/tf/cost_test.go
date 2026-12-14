package tf

import (
	"math"
	"os"
	"strings"
	"testing"
)

func estimate(t *testing.T, file, region string) *Cost {
	t.Helper()
	b, err := os.ReadFile("testdata/" + file)
	if err != nil {
		t.Fatal(err)
	}
	c, err := EstimateCost(b, region)
	if err != nil {
		t.Fatal(err)
	}
	return c
}

func line(c *Cost, label string) *CostLine {
	for i := range c.Lines {
		if c.Lines[i].Label == label {
			return &c.Lines[i]
		}
	}
	return nil
}

func near(a, b float64) bool { return math.Abs(a-b) < 0.02 }

func TestEstimateCostVotingApp(t *testing.T) {
	c := estimate(t, "cost-voting.json", "us-east-1")
	// 5 × (0.25 vCPU × 0.03238 + 0.5 GB × 0.00356) + 2 × (0.0225 + 0.008) + 0.045 + 0.005 per hour,
	// plus 2 internet-facing ALBs × 2 public IPv4 addresses × 0.005.
	tests := []struct {
		label   string
		count   int
		monthly float64
	}{
		{"ECS Fargate tasks (ARM64)", 5, 5 * (0.25*0.03238 + 0.5*0.00356) * 730},
		{"ALB", 2, 2 * 0.0305 * 730},
		{"NAT gateway", 1, 32.85},
		{"Elastic IP (public IPv4)", 1, 3.65},
		{"Public IPv4 (internet-facing load balancer)", 4, 4 * 3.65},
	}
	for _, tt := range tests {
		l := line(c, tt.label)
		if l == nil {
			t.Fatalf("no %q line in %+v", tt.label, c.Lines)
		}
		if l.Count != tt.count || !near(l.MonthlyUSD, tt.monthly) {
			t.Errorf("%s = %d × $%.2f, want %d × $%.2f", tt.label, l.Count, l.MonthlyUSD, tt.count, tt.monthly)
		}
	}
	if !near(c.MonthlyUSD, 0.180375*730) || !near(c.DailyUSD, 0.180375*24) {
		t.Errorf("total = $%.2f/month $%.2f/day", c.MonthlyUSD, c.DailyUSD)
	}
	if c.Destroy || len(c.NotEstimated) != 0 {
		t.Errorf("destroy=%v not estimated=%v", c.Destroy, c.NotEstimated)
	}
	if got := c.Summary(); got != "~$4.33/day · $131.67/month (built-in estimate)" {
		t.Errorf("Summary = %q", got)
	}
	if got := c.Top(2); got != "top: ALB $1.46/day, ECS Fargate tasks (ARM64) $1.18/day" {
		t.Errorf("Top = %q", got)
	}
	if !strings.Contains(c.Label(), PriceDate) {
		t.Errorf("Label = %q", c.Label())
	}
}

func TestEstimateCostMixedAndUnknown(t *testing.T) {
	c := estimate(t, "cost-mixed.json", "eu-west-1")
	tests := []struct {
		label   string
		monthly float64
	}{
		{"RDS db.t4g.micro", 0.016*730 + 20*0.115},
		{"ElastiCache cache.t4g.micro", 2 * 0.016 * 730},
		{"EKS control plane", 73},
		{"EKS nodes t4g.medium", 2 * 0.0336 * 730},
		{"KMS key", 1},
		{"Secrets Manager secret", 0.40},
		{"EBS volume", 0.80},
		{"lambda function", 0},
	}
	for _, tt := range tests {
		l := line(c, tt.label)
		if l == nil || !near(l.MonthlyUSD, tt.monthly) {
			t.Errorf("%s = %+v, want $%.2f", tt.label, l, tt.monthly)
		}
	}
	if l := line(c, "lambda function"); l == nil || !l.Usage {
		t.Errorf("lambda should be usage-based: %+v", l)
	}
	if len(c.NotEstimated) != 1 || c.NotEstimated[0] != "aws_redshift_cluster ×1" {
		t.Errorf("not estimated = %v", c.NotEstimated)
	}
	if !near(c.RemovedUSD, 32.85) {
		t.Errorf("removed = %.2f, want the deleted NAT gateway", c.RemovedUSD)
	}
	if !strings.Contains(strings.Join(c.Assumptions, " "), "eu-west-1 is not in the price table") {
		t.Errorf("assumptions miss the region note: %v", c.Assumptions)
	}
}

func TestEstimateCostDestroyAndInfracost(t *testing.T) {
	plan := `{"format_version":"1.2","resource_changes":[
 {"address":"aws_nat_gateway.n","mode":"managed","type":"aws_nat_gateway","name":"n","change":{"actions":["delete"],"before":{},"after":null}},
 {"address":"aws_vpc.v","mode":"managed","type":"aws_vpc","name":"v","change":{"actions":["delete"],"before":{},"after":null}}]}`
	c, err := EstimateCost([]byte(plan), "")
	if err != nil {
		t.Fatal(err)
	}
	if !c.Destroy || c.Summary() != "stops ~$1.08/day · $32.85/month (built-in estimate)" {
		t.Errorf("destroy summary = %q (destroy=%v)", c.Summary(), c.Destroy)
	}
	c.UseInfracost("not a number")
	if c.Infracost != "" {
		t.Errorf("unparseable infracost output used: %q", c.Infracost)
	}
	c.UseInfracost("60.00 USD/month")
	if m, d := c.Total(); m != 60 || !near(d, 60*24/730.0) || c.Label() != "infracost estimate" {
		t.Errorf("infracost total = %.2f %.2f %q", m, d, c.Label())
	}
}

func TestEstimateCostLoadBalancerPublicIPv4(t *testing.T) {
	plan := func(after string) []byte {
		return []byte(`{"format_version":"1.2","resource_changes":[{"address":"aws_lb.this","mode":"managed","type":"aws_lb",
			"name":"this","change":{"actions":["create"],"before":null,"after":` + after + `}}]}`)
	}
	for _, tt := range []struct {
		name  string
		after string
		ips   int
	}{
		{"internet-facing, subnets unknown at plan time", `{"internal":false,"load_balancer_type":"application"}`, 2},
		{"internet-facing, three subnets", `{"internal":false,"subnets":["a","b","c"]}`, 3},
		{"internal", `{"internal":true,"subnets":["a","b"]}`, 0},
	} {
		c, err := EstimateCost(plan(tt.after), "us-east-1")
		if err != nil {
			t.Fatal(err)
		}
		got := 0
		if l := line(c, "Public IPv4 (internet-facing load balancer)"); l != nil {
			got = l.Count
		}
		if got != tt.ips {
			t.Errorf("%s: %d public IPv4 addresses, want %d", tt.name, got, tt.ips)
		}
	}
}
