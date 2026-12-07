package spec

import (
	"strings"
	"testing"
)

func staticSpec() *Spec {
	return &Spec{
		APIVersion: APIVersion, App: "site", Environment: "dev",
		Target:    Target{Cloud: "aws", Runtime: "static"},
		Services:  []Service{{Name: "web", Build: &Build{Context: "."}, Public: true, HealthPath: "/", Replicas: 1}},
		Resources: []Resource{{Name: "site", Kind: "bucket"}, {Name: "cdn", Kind: "cdn", Origin: "bucket:site"}},
	}
}

func TestStaticRuntime(t *testing.T) {
	s := staticSpec()
	if err := s.Validate(); err != nil {
		t.Fatalf("a static site with a bucket and a CDN must validate: %v", err)
	}
	if s.RegistryImage(s.Services[0]) {
		t.Error("a static site is uploaded files, never a registry image")
	}
	for name, c := range map[string]struct {
		mut  func(*Spec)
		want string
	}{
		"no cdn":       {func(s *Spec) { s.Resources = s.Resources[:1] }, "cdn resource with origin bucket"},
		"image":        {func(s *Spec) { s.Services[0].Image = "nginx:1.29" }, "no image"},
		"dockerfile":   {func(s *Spec) { s.Services[0].Build.Dockerfile = "Dockerfile" }, "directory of the site files"},
		"port":         {func(s *Spec) { s.Services[0].Port = 80 }, "no port"},
		"escaping dir": {func(s *Spec) { s.Services[0].Build.Context = "../x" }, "inside the repository"},
	} {
		s := staticSpec()
		c.mut(s)
		if err := s.Validate(); err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%s: got %v, want %q", name, err, c.want)
		}
	}
}

func TestComposeHostRuntime(t *testing.T) {
	s := valid()
	s.Target.Runtime = "compose-host"
	s.Target.ComposeFiles = []string{"docker-compose.yml", "docker-compose.server.yml"}
	s.Services[0].CPU, s.Services[0].Memory = 300, 300 // no Fargate sizing on a compose host
	if err := s.Validate(); err != nil {
		t.Fatal(err)
	}
	if s.RegistryImage(s.Services[1]) {
		t.Error("a compose host builds its own images from the bundle")
	}
	s.Target.ComposeFiles = nil
	if err := s.Validate(); err == nil || !strings.Contains(err.Error(), "compose_files") {
		t.Errorf("missing compose files must fail: %v", err)
	}
	s.Target.ComposeFiles = []string{"../outside.yml"}
	if err := s.Validate(); err == nil || !strings.Contains(err.Error(), "inside the repository") {
		t.Errorf("compose file outside the repo must fail: %v", err)
	}
	s.Target.Cloud, s.Target.ComposeFiles = "gcp", []string{"compose.yaml"}
	if err := s.Validate(); err == nil || !strings.Contains(err.Error(), "only available on aws") {
		t.Errorf("compose-host on gcp must fail: %v", err)
	}
}

func TestAppRunnerIsNotARuntime(t *testing.T) {
	// App Runner is closed to new customers: no runtime maps to module apprunner-service.
	s := valid()
	s.Target.Runtime = "managed-web"
	if err := s.Validate(); err == nil || !strings.Contains(err.Error(), "target.runtime must be one of") {
		t.Errorf("managed-web must be rejected: %v", err)
	}
}
