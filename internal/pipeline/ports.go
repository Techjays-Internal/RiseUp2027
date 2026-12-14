package pipeline

import (
	"fmt"

	"infra-pilot/internal/spec"
)

// unprivilegedPort is the port a service with an infra-pilot-generated Dockerfile listens on when
// the AI picked a privileged one (below 1024).
const unprivilegedPort = 8080

// unprivilegedPorts moves services whose Dockerfile infra-pilot generates off ports below 1024.
// Generated images run as a non-root user, which cannot bind those ports; the load balancer still
// serves users on 80/443 and forwards to the service port. Deterministic, not left to the AI.
func unprivilegedPorts(s *spec.Spec) []string {
	var notes []string
	for i := range s.Services {
		sv := &s.Services[i]
		if sv.Build == nil || !sv.Build.Generate || sv.Port <= 0 || sv.Port >= 1024 {
			continue
		}
		notes = append(notes, fmt.Sprintf("Service %s: port %d -> %d (the generated image runs as a non-root user, which cannot bind ports below 1024; the load balancer still listens on 80 and forwards to %d).", sv.Name, sv.Port, unprivilegedPort, unprivilegedPort))
		sv.Port = unprivilegedPort
	}
	return notes
}
