package generate

import (
	"strings"
	"testing"

	"infra-pilot/internal/spec"
)

var lib = map[string][]string{"aws": {"network", "ecs-service", "kms"}}

const okTF = `
variable "images" {
  type    = map(string)
  default = {}
}
locals { tags = { app = "x" } }
module "kms" {
  source = "MODULES/aws/kms"
  name   = "x"
}
output "a" { value = 1 }
`

func TestGuardAcceptsLibraryModules(t *testing.T) {
	if errs := GuardMain([]byte(okTF), GuardOptions{Library: lib}); len(errs) != 0 {
		t.Fatalf("unexpected violations: %v", errs)
	}
}

func TestGuardRejects(t *testing.T) {
	cases := map[string]string{
		"resource block":   okTF + `resource "aws_s3_bucket" "b" { bucket = "x" }`,
		"data block":       okTF + `data "aws_region" "r" {}`,
		"provider block":   okTF + `provider "aws" {}`,
		"registry module":  okTF + `module "vpc" { source = "terraform-aws-modules/vpc/aws" }`,
		"unknown module":   okTF + `module "x" { source = "MODULES/aws/not-a-module" }`,
		"escaping path":    okTF + `module "x" { source = "MODULES/aws/../../etc" }`,
		"computed source":  okTF + `module "x" { source = "MODULES/aws/${local.m}" }`,
		"extra variable":   okTF + `variable "region" {}`,
		"duplicate images": okTF + `variable "images" {}`,
		"syntax error":     okTF + `module "x" {`,
		"missing variable": strings.Replace(okTF, `variable "images"`, `locals`, 1),
		"terraform block":  okTF + `terraform { backend "local" {} }`,
		"top-level attr":   okTF + `x = 1`,
		"numeric source":   okTF + `module "x" { source = 42 }`,
	}
	for name, src := range cases {
		if errs := GuardMain([]byte(src), GuardOptions{Library: lib}); len(errs) == 0 {
			t.Errorf("%s: expected a violation, got none", name)
		}
	}
}

func TestResolveSources(t *testing.T) {
	out, err := ResolveSources([]byte(`source = "MODULES/aws/kms"`), "/p/deployments/app/terraform", "/p")
	if err != nil {
		t.Fatal(err)
	}
	if want := `source = "../../../modules/aws/kms"`; string(out) != want {
		t.Errorf("got %s want %s", out, want)
	}
}

func TestGuardAllowsFunctionPackages(t *testing.T) {
	src := okTF + `variable "function_packages" {
  type    = map(string)
  default = {}
}
`
	if errs := GuardMain([]byte(src), GuardOptions{Library: lib}); len(errs) != 0 {
		t.Fatalf("function_packages must be allowed: %v", errs)
	}
}

func TestAIWrittenFiles(t *testing.T) {
	for name, want := range map[string]bool{"main.tf": true, "/x/custom.tf": true, "providers.tf": false, "backend.tf": false} {
		if aiWritten(name) != want {
			t.Errorf("aiWritten(%q) != %v", name, want)
		}
	}
}

func TestGuardFiles(t *testing.T) {
	s := &spec.Spec{Services: []spec.Service{{Name: "ingress", Files: []spec.File{{Path: "/etc/nginx/conf.d/default.conf", Source: "ingress.conf"}}}}}
	if errs := GuardFiles(`config_files = { "/etc/nginx/conf.d/default.conf" = file("${path.module}/files/ingress/default.conf") }`, s); len(errs) != 0 {
		t.Fatalf("valid wiring rejected: %v", errs)
	}
	bad := `x = { for p, src in {"/etc/nginx/conf.d/default.conf" = "${path.module}/files/ingress/ingress.conf"} : p => file(src) if fileexists(src) }`
	if errs := GuardFiles(bad, s); len(errs) != 2 {
		t.Fatalf("want 2 problems, got %v", errs)
	}
}

func TestGuardLocalEndpoints(t *testing.T) {
	s := &spec.Spec{}
	bad := `output "endpoints" { value = { vote = "http://localhost:80", result = "http://localhost:80" } }`
	if errs := GuardFiles(bad, s); len(errs) < 2 {
		t.Fatalf("want privileged and duplicate port errors, got %v", errs)
	}
	good := `output "endpoints" { value = { vote = "http://localhost:8080", result = "http://localhost:8081" } }`
	if errs := GuardFiles(good, s); len(errs) != 0 {
		t.Fatalf("valid endpoints rejected: %v", errs)
	}
}

func TestGuardTiersAllowed(t *testing.T) {
	main := okTF + `
module "alb" {
  source  = "terraform-aws-modules/alb/aws"
  version = "10.5.1"
}`
	if errs := GuardMain([]byte(main), tierOpts); len(errs) != 0 {
		t.Fatalf("Tier 2 pinned allowlisted module rejected: %v", errs)
	}
	custom := `resource "aws_lb" "custom_public" { name = "x" }
resource "aws_lb_listener" "custom_http" { port = 80 }`
	if errs := GuardCustom([]byte(custom), tierOpts); len(errs) != 0 {
		t.Fatalf("Tier 3 custom resources rejected: %v", errs)
	}
}

func TestGuardTiersRejected(t *testing.T) {
	mainCases := map[string]string{
		"registry not allowlisted": `module "x" {
  source  = "cloudposse/alb/aws"
  version = "1.0.0"
}`,
		"registry without version": `module "x" { source = "terraform-aws-modules/alb/aws" }`,
		"registry version range": `module "x" {
  source  = "terraform-aws-modules/alb/aws"
  version = "~> 10.5"
}`,
		"registry submodule path": `module "x" {
  source  = "terraform-aws-modules/alb/aws//modules/x"
  version = "1.0.0"
}`,
		"git source": `module "x" { source = "git::https://example.com/x.git" }`,
		"library with version": `module "x" {
  source  = "MODULES/aws/kms"
  version = "1.0.0"
}`,
		"resource in main.tf": `resource "aws_lb" "custom_x" {}`,
	}
	for name, extra := range mainCases {
		if errs := GuardMain([]byte(okTF+"\n"+extra), tierOpts); len(errs) == 0 {
			t.Errorf("main.tf %s: expected a violation", name)
		}
	}
	customCases := map[string]string{
		"name without prefix": `resource "aws_lb" "public" {}`,
		"unknown type":        `resource "aws_not_real" "custom_x" {}`,
		"module in custom":    `module "x" { source = "MODULES/aws/kms" }`,
		"data in custom":      `data "aws_region" "custom_r" {}`,
		"provider in custom":  `provider "aws" {}`,
	}
	for name, src := range customCases {
		if errs := GuardCustom([]byte(src), tierOpts); len(errs) == 0 {
			t.Errorf("custom.tf %s: expected a violation", name)
		}
	}
	off := tierOpts
	off.AllowCustom = false
	if errs := GuardCustom([]byte(`resource "aws_lb" "custom_x" {}`), off); len(errs) == 0 {
		t.Error("Tier 3 must be rejected when disabled")
	}
}

var tierOpts = GuardOptions{
	Library:           map[string][]string{"aws": {"network", "ecs-service", "kms"}},
	RegistryAllowlist: []string{"terraform-aws-modules/"},
	AllowCustom:       true,
	ResourceTypes:     map[string]bool{"aws_lb": true, "aws_lb_listener": true},
}

func TestGuardWorkloads(t *testing.T) {
	s := &spec.Spec{App: "notes", Services: []spec.Service{{Name: "web"}}, Datastores: []spec.Datastore{{Name: "db"}}}
	ok := []byte(`module "web" {
  source = "MODULES/aws/ecs-service"
  name   = "web"
}
module "db" {
  source = "MODULES/aws/ecs-service"
  name   = "${local.prefix}-db"
}
module "kms" {
  source = "MODULES/aws/kms-key"
  name   = "notes"
}
`)
	if errs := GuardWorkloads(ok, s); len(errs) != 0 {
		t.Fatalf("spec workloads must pass: %v", errs)
	}
	bad := []byte(`module "debug_shell" {
  source = "MODULES/aws/ecs-service"
  name   = "debug-shell"
  image  = "alpine/socat"
}
`)
	errs := GuardWorkloads(bad, s)
	if len(errs) != 1 || !strings.Contains(errs[0], "debug-shell") {
		t.Fatalf("a workload outside the spec must be rejected: %v", errs)
	}
}
