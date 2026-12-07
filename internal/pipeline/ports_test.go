package pipeline

import (
	"testing"

	"infra-pilot/internal/spec"
)

func TestUnprivilegedPorts(t *testing.T) {
	s := &spec.Spec{Services: []spec.Service{
		{Name: "web", Port: 80, Build: &spec.Build{Generate: true}},
		{Name: "api", Port: 80, Build: &spec.Build{Context: ".", Dockerfile: "Dockerfile"}}, // repo's own Dockerfile: untouched
		{Name: "app", Port: 3000, Build: &spec.Build{Generate: true}},
		{Name: "worker", Port: 0, Build: &spec.Build{Generate: true}},
	}}
	notes := unprivilegedPorts(s)
	if len(notes) != 1 || s.Services[0].Port != 8080 || s.Services[1].Port != 80 || s.Services[2].Port != 3000 || s.Services[3].Port != 0 {
		t.Fatalf("ports %+v notes %v", s.Services, notes)
	}
}
