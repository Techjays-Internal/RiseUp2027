package tf

import (
	"os"
	"path/filepath"
	"testing"
)

const plan = `{"format_version":"1.2","terraform_version":"1.17.2","resource_changes":[
 {"address":"module.web.aws_ecs_service.this","mode":"managed","type":"aws_ecs_service","name":"this","change":{"actions":["create"]}},
 {"address":"module.db.aws_db_instance.this","mode":"managed","type":"aws_db_instance","name":"this","change":{"actions":["delete","create"]}},
 {"address":"module.net.aws_vpc.this","mode":"managed","type":"aws_vpc","name":"this","change":{"actions":["update"]}},
 {"address":"module.old.aws_s3_bucket.this","mode":"managed","type":"aws_s3_bucket","name":"this","change":{"actions":["delete"]}},
 {"address":"module.x.aws_iam_role.this","mode":"managed","type":"aws_iam_role","name":"this","change":{"actions":["no-op"]}},
 {"address":"data.aws_region.r","mode":"data","type":"aws_region","name":"r","change":{"actions":["read"]}}]}`

func TestSummarise(t *testing.T) {
	s, err := Summarise([]byte(plan))
	if err != nil {
		t.Fatal(err)
	}
	if s.Create != 1 || s.Update != 1 || s.Replace != 1 || s.Delete != 1 || s.NoOp != 1 {
		t.Errorf("counts wrong: %+v", s)
	}
	if len(s.Risky) != 2 {
		t.Errorf("destructive changes = %v, want replace + delete", s.Risky)
	}
}

func TestFingerprintChangesWithPlanOrLock(t *testing.T) {
	d := t.TempDir()
	p, l := filepath.Join(d, "plan.bin"), filepath.Join(d, "lock.hcl")
	os.WriteFile(p, []byte("plan-1"), 0o600)
	os.WriteFile(l, []byte("lock-1"), 0o600)
	a, _ := Fingerprint(p, l)
	os.WriteFile(p, []byte("plan-2"), 0o600)
	b, _ := Fingerprint(p, l)
	os.WriteFile(p, []byte("plan-1"), 0o600)
	os.WriteFile(l, []byte("lock-2"), 0o600)
	c, _ := Fingerprint(p, l)
	if a == b || a == c || b == c {
		t.Fatal("fingerprint must change when the plan or the provider lock changes")
	}
}
