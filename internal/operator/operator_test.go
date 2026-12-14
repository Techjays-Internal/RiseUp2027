package operator

import (
	"context"
	"errors"
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func fixed(ip string) func(context.Context) (string, error) {
	return func(context.Context) (string, error) { return ip, nil }
}

func TestContains(t *testing.T) {
	for _, c := range []struct {
		cidrs []string
		ip    string
		want  bool
	}{
		{[]string{"203.0.113.7/32"}, "203.0.113.7", true},
		{[]string{"203.0.113.7/32"}, "203.0.113.8", false},
		{[]string{"198.51.100.0/24", "203.0.113.0/28"}, "203.0.113.9", true},
		{[]string{"203.0.113.7"}, "203.0.113.7", true},
		{[]string{"not-a-cidr"}, "203.0.113.7", false},
		{[]string{"203.0.113.7/32"}, "", false},
	} {
		if got := Contains(c.cidrs, c.ip); got != c.want {
			t.Errorf("Contains(%v, %q) = %v", c.cidrs, c.ip, got)
		}
	}
}

func TestParseCIDRs(t *testing.T) {
	if got := ParseCIDRs(` ["203.0.113.7/32", " 198.51.100.0/24 ", ""] `); len(got) != 2 || got[1] != "198.51.100.0/24" {
		t.Fatalf("got %v", got)
	}
	for _, bad := range []string{"", "203.0.113.7/32", "{}", "null"} {
		if got := ParseCIDRs(bad); got != nil {
			t.Errorf("ParseCIDRs(%q) = %v", bad, got)
		}
	}
}

// 12 Dec 2026 drill 1b: deployed with one IP, checked from another.
func TestCheckDetectsIPChange(t *testing.T) {
	a := Check(context.Background(), []string{"198.51.100.23/32"}, "terraform output operator_cidrs", fixed("203.0.113.7"))
	if !a.Blocked() || !a.Known || a.Allowed {
		t.Fatalf("%+v", a)
	}
	if m := a.Message(); !strings.Contains(m, "checks will fail because your IP changed") || !strings.Contains(m, "redeploy or update operator_cidrs") || !strings.Contains(m, "203.0.113.7") {
		t.Errorf("Message = %q", m)
	}
	if s := a.Summary(); strings.Contains(s, "203.0.113.7") || strings.Contains(s, "198.51.100.23") || !strings.Contains(s, "not a service fault") {
		t.Errorf("Summary must carry no address: %q", s)
	}
	if ips := a.IPs(); len(ips) != 2 || ips[0] != "203.0.113.7" || ips[1] != "198.51.100.23" {
		t.Errorf("IPs = %v", ips)
	}
}

func TestCheckAllowedAndUnknown(t *testing.T) {
	if a := Check(context.Background(), []string{"203.0.113.0/24"}, "x", fixed("203.0.113.7")); a.Blocked() || !a.Allowed || a.Summary() != "" {
		t.Fatalf("allowed: %+v", a)
	}
	if a := Check(context.Background(), nil, "", fixed("203.0.113.7")); a.Known || a.Blocked() {
		t.Fatalf("no allow-list: nothing known: %+v", a)
	}
	a := Check(context.Background(), []string{"203.0.113.7/32"}, "x", func(context.Context) (string, error) { return "", errors.New("offline") })
	if a.Known || a.Blocked() || !strings.Contains(a.Note, "offline") {
		t.Fatalf("lookup failure is unknown, never blocked: %+v", a)
	}
}

func TestEgressIP(t *testing.T) {
	srv := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { fmt.Fprintln(w, "203.0.113.7") }))
	defer srv.Close()
	old := CheckIPURL
	defer func() { CheckIPURL = old }()
	CheckIPURL = srv.URL
	if ip, err := EgressIP(context.Background()); err != nil || ip != "203.0.113.7" {
		t.Fatalf("%q %v", ip, err)
	}
	bad := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) { fmt.Fprintln(w, "<html>") }))
	defer bad.Close()
	CheckIPURL = bad.URL
	if _, err := EgressIP(context.Background()); err == nil {
		t.Fatal("a non-IP answer is an error")
	}
}
