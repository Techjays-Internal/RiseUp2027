package spec

import (
	"strings"
	"testing"
)

func valid() *Spec {
	return &Spec{
		APIVersion: APIVersion, App: "shop", Environment: "dev",
		Target: Target{Cloud: "aws", Runtime: "serverless-container", Region: "us-east-1"},
		Services: []Service{
			{Name: "web", Image: "nginx:1.29", Port: 80, Public: true, HealthPath: "/", CPU: 256, Memory: 512, Replicas: 1,
				Env:       []EnvVar{{Name: "API_ADDR", Value: "api.shop.local:8080"}},
				SecretEnv: []EnvVar{{Name: "SESSION_SECRET", Value: "secret:session"}, {Name: "DATABASE_URL", Value: "datastore:db.url"}}},
			{Name: "api", Build: &Build{Context: "api", Dockerfile: "api/Dockerfile"}, Port: 8080, CPU: 512, Memory: 1024, Replicas: 1},
		},
		Datastores: []Datastore{{Name: "db", Engine: "postgres", Version: "19", Mode: "managed", Database: "shop", Username: "app"}},
		Secrets:    []Secret{{Name: "session", Length: 48}},
	}
}

func TestValidSpec(t *testing.T) {
	if err := valid().Validate(); err != nil {
		t.Fatal(err)
	}
}

func TestInvalidSpecs(t *testing.T) {
	cases := map[string]struct {
		mut  func(*Spec)
		want string
	}{
		"secret in plain env":      {func(s *Spec) { s.Services[0].Env = append(s.Services[0].Env, EnvVar{"DB_PASSWORD", "hunter2"}) }, "looks like a secret"},
		"image and build":          {func(s *Spec) { s.Services[1].Image = "x:1" }, "exactly one of image or build"},
		"bad fargate size":         {func(s *Spec) { s.Services[0].Memory = 300 }, "not a valid Fargate size"},
		"unknown secret ref":       {func(s *Spec) { s.Services[0].SecretEnv[0].Value = "secret:nope" }, "unknown secret"},
		"unknown datastore ref":    {func(s *Spec) { s.Services[0].SecretEnv[1].Value = "datastore:nope.url" }, "unknown datastore"},
		"malformed ref":            {func(s *Spec) { s.Services[0].SecretEnv[0].Value = "plain-text" }, "must reference"},
		"duplicate names":          {func(s *Spec) { s.Services[1].Name = "db" }, "duplicates"},
		"public without port":      {func(s *Spec) { s.Services[0].Port = 0 }, "public services need a port"},
		"container without image":  {func(s *Spec) { s.Datastores[0].Mode = "container" }, "container mode needs image"},
		"bad engine":               {func(s *Spec) { s.Datastores[0].Engine = "oracle" }, "engine must be"},
		"bad name":                 {func(s *Spec) { s.Services[0].Name = "Web_App" }, "invalid name"},
		"short secret":             {func(s *Spec) { s.Secrets[0].Length = 8 }, "length must be"},
		"generate with dockerfile": {func(s *Spec) { s.Services[1].Build.Generate = true }, "build.generate needs"},
		"generate without context": {func(s *Spec) { s.Services[1].Build = &Build{Generate: true} }, "build.generate needs"},
		"build without dockerfile": {func(s *Spec) { s.Services[1].Build = &Build{Context: "api"} }, "build needs context and dockerfile"},
	}
	for name, c := range cases {
		s := valid()
		c.mut(s)
		err := s.Validate()
		if err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%s: got %v, want error containing %q", name, err, c.want)
		}
	}
}

func TestGenerateBuildIsValid(t *testing.T) {
	s := valid()
	s.Services[1].Build = &Build{Context: ".", Generate: true}
	if err := s.Validate(); err != nil {
		t.Fatalf("generated-Dockerfile build must be valid: %v", err)
	}
}

func TestNonSecretSettingAllowed(t *testing.T) {
	s := valid()
	s.Services[0].Env = append(s.Services[0].Env, EnvVar{"DOCS_AUTH_COOKIE_SECURE", "false"})
	if err := s.Validate(); err != nil {
		t.Fatalf("configuration flags mentioning secrets must be allowed: %v", err)
	}
}

func multi() *Spec {
	s := valid()
	s.Resources = []Resource{
		{Name: "jobs", Kind: "queue"},
		{Name: "events", Kind: "topic", Subscribers: []string{"queue:jobs"}},
		{Name: "assets", Kind: "bucket"},
		{Name: "assets-cdn", Kind: "cdn", Origin: "bucket:assets"},
		{Name: "todos", Kind: "table", HashKey: "id"},
		{Name: "model", Kind: "ml-endpoint", ModelImage: "ghcr.io/example/model:1"},
	}
	s.Services = append(s.Services,
		Service{Name: "worker", Runtime: "function", Replicas: 1, CPU: 256, Memory: 512,
			Function: &Function{Handler: "worker.handle", Runtime: "python3.13", Trigger: "queue", Package: "worker", Queue: "jobs"}},
		Service{Name: "vmapp", Runtime: "vm", Image: "nginx:1.29", Port: 80, CPU: 256, Memory: 512, Replicas: 1,
			Env: []EnvVar{{Name: "QUEUE_URL", Value: "resource:jobs.url"}}},
	)
	return s
}

func TestMultiRuntimeSpecValid(t *testing.T) {
	s := multi()
	if err := s.Validate(); err != nil {
		t.Fatal(err)
	}
	if got := s.RuntimesUsed(); strings.Join(got, ",") != "function,serverless-container,vm" {
		t.Errorf("RuntimesUsed = %v", got)
	}
}

func TestMultiRuntimeInvalid(t *testing.T) {
	cases := map[string]struct {
		mut  func(*Spec)
		want string
	}{
		"function without block":   {func(s *Spec) { s.Services[2].Function = nil }, "needs a function block"},
		"function with image":      {func(s *Spec) { s.Services[2].Image = "x:1" }, "packaged from function.package"},
		"function bad trigger":     {func(s *Spec) { s.Services[2].Function.Trigger = "email" }, "function.trigger must be"},
		"queue trigger unknown":    {func(s *Spec) { s.Services[2].Function.Queue = "nope" }, "queue trigger needs"},
		"package escapes repo":     {func(s *Spec) { s.Services[2].Function.Package = "../x" }, "repo-relative"},
		"bad service runtime":      {func(s *Spec) { s.Services[3].Runtime = "mainframe" }, "runtime must be"},
		"function block on vm":     {func(s *Spec) { s.Services[3].Function = &Function{} }, "only valid for runtime function"},
		"cdn bad origin":           {func(s *Spec) { s.Resources[3].Origin = "bucket:jobs" }, "is not a bucket resource"},
		"cdn unknown service":      {func(s *Spec) { s.Resources[3].Origin = "service:nope" }, "does not exist"},
		"table without key":        {func(s *Spec) { s.Resources[4].HashKey = "" }, "needs hash_key"},
		"ml without image":         {func(s *Spec) { s.Resources[5].ModelImage = "" }, "needs model_image"},
		"bad kind":                 {func(s *Spec) { s.Resources[0].Kind = "mainframe" }, "kind must be"},
		"subscriber not queue":     {func(s *Spec) { s.Resources[1].Subscribers = []string{"queue:assets"} }, "must be queue:"},
		"unknown resource ref":     {func(s *Spec) { s.Services[3].Env[0].Value = "resource:nope.url" }, "unknown resource"},
		"bad resource attr":        {func(s *Spec) { s.Services[3].Env[0].Value = "resource:jobs.password" }, "must reference resource"},
		"fifo on bucket":           {func(s *Spec) { s.Resources[2].Fifo = true }, "fifo is only valid"},
		"resource duplicates name": {func(s *Spec) { s.Resources[0].Name = "web" }, "duplicates"},
	}
	for name, c := range cases {
		s := multi()
		c.mut(s)
		err := s.Validate()
		if err == nil || !strings.Contains(err.Error(), c.want) {
			t.Errorf("%s: got %v, want error containing %q", name, err, c.want)
		}
	}
}

func TestGCPServerlessSkipsFargateSizes(t *testing.T) {
	s := valid()
	s.Target = Target{Cloud: "gcp", Runtime: "serverless-container", Region: "us-central1"}
	s.Services[0].Memory = 300
	if err := s.Validate(); err != nil && strings.Contains(err.Error(), "Fargate") {
		t.Fatalf("Fargate sizes must only apply to AWS: %v", err)
	}
}
