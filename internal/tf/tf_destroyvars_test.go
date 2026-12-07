package tf

import (
	"os"
	"path/filepath"
	"reflect"
	"testing"
)

func TestDestroyPlaceholdersOnlyWhenDeclaredAndUnset(t *testing.T) {
	dir := t.TempDir()
	r := &Runner{Dir: dir}
	t.Setenv("TF_VAR_operator_cidrs", "")
	if got := r.destroyPlaceholders(); len(got) != 0 {
		t.Fatalf("no variable declared: want nothing, got %v", got)
	}
	if err := os.WriteFile(filepath.Join(dir, "operator.tf"), []byte(`variable "operator_cidrs" {}`), 0o600); err != nil {
		t.Fatal(err)
	}
	if got, want := r.destroyPlaceholders(), []string{`-var=operator_cidrs=["192.0.2.1/32"]`}; !reflect.DeepEqual(got, want) {
		t.Fatalf("declared and unset: got %v, want %v", got, want)
	}
	r.Env = []string{`TF_VAR_operator_cidrs=["10.0.0.1/32"]`}
	if got := r.destroyPlaceholders(); len(got) != 0 {
		t.Fatalf("set by the operator: the real value must be used, got %v", got)
	}
}
