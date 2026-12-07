package build

import "testing"

func TestPrivilegedPortIssues(t *testing.T) {
	bad := "FROM nginxinc/nginx-unprivileged:1.27-alpine\nUSER root\nRUN apk add libcap && setcap 'cap_net_bind_service=+ep' /usr/sbin/nginx\nUSER 101\nEXPOSE 80\n"
	if got := PrivilegedPortIssues(bad); len(got) != 2 {
		t.Fatalf("want 2 issues, got %v", got)
	}
	good := "FROM nginxinc/nginx-unprivileged:1.27-alpine\nUSER 101\nEXPOSE 8080\n"
	if got := PrivilegedPortIssues(good); len(got) != 0 {
		t.Fatalf("unexpected issues: %v", got)
	}
	rootLow := "FROM nginx:1.27\nEXPOSE 80\n" // no USER: root, allowed (the trivy scan judges root)
	if got := PrivilegedPortIssues(rootLow); len(got) != 0 {
		t.Fatalf("root image flagged: %v", got)
	}
}
