package generate

import (
	"testing"

	"github.com/hashicorp/hcl/v2"
	"github.com/hashicorp/hcl/v2/hclsyntax"
)

func TestGuardFileCallsAllowsPackageHashes(t *testing.T) {
	src := []byte(`module "fn" {
  source_code_hash = filebase64sha256(var.function_packages["create"])
  leak             = file(var.function_packages["create"])
  creds            = filesha256("/Users/me/.aws/credentials")
}
`)
	f, diags := hclsyntax.ParseConfig(src, "main.tf", hcl.InitialPos)
	if diags.HasErrors() {
		t.Fatal(diags)
	}
	errs := guardFileCalls(src, f.Body.(*hclsyntax.Body), "main.tf")
	if len(errs) != 2 {
		t.Fatalf("want 2 errors (file() content read and the outside hash), got %v", errs)
	}
}
