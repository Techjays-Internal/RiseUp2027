package build

import (
	"regexp"
	"strconv"
	"strings"
)

var (
	exposeRx = regexp.MustCompile(`(?im)^\s*EXPOSE\s+(\d+)`)
	userRx   = regexp.MustCompile(`(?im)^\s*USER\s+(\S+)`)
)

// PrivilegedPortIssues rejects a generated Dockerfile that runs as a non-root user on a port
// below 1024 or works around that with a file capability (setcap cap_net_bind_service). A
// non-root process cannot bind such a port, so the container crashes at start-up (seen on real
// AWS, 2026-12-04); the clean fix is an unprivileged port (8080) behind the load balancer.
func PrivilegedPortIssues(dockerfile string) []string {
	var out []string
	low := strings.ToLower(dockerfile)
	if strings.Contains(low, "setcap") || strings.Contains(low, "cap_net_bind_service") {
		out = append(out, "do not grant cap_net_bind_service with setcap: listen on the unprivileged port you were given (8080 or above) instead")
	}
	users := userRx.FindAllStringSubmatch(dockerfile, -1)
	nonRoot := len(users) > 0 && !isRoot(users[len(users)-1][1])
	if nonRoot {
		for _, m := range exposeRx.FindAllStringSubmatch(dockerfile, -1) {
			if n, err := strconv.Atoi(m[1]); err == nil && n > 0 && n < 1024 {
				out = append(out, "the container runs as a non-root user but exposes port "+m[1]+": a non-root process cannot bind ports below 1024; listen on the port you were given (8080 or above)")
			}
		}
	}
	return out
}

func isRoot(u string) bool {
	u = strings.Trim(strings.SplitN(u, ":", 2)[0], `"'`)
	return u == "root" || u == "0"
}
