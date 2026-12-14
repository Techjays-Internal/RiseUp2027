package build

import (
	"archive/tar"
	"bytes"
	"compress/gzip"
	"context"
	"crypto/rand"
	"encoding/json"
	"errors"
	"io"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/spec"
)

func put(t *testing.T, root, rel, content string) {
	t.Helper()
	p := filepath.Join(root, filepath.FromSlash(rel))
	if err := os.MkdirAll(filepath.Dir(p), 0o755); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(p, []byte(content), 0o644); err != nil {
		t.Fatal(err)
	}
}

const bosCompose = `services:
  salesops:
    build: ../BOS-SalesOps
    ports: ["80:3000"]
  brain:
    build:
      context: ../bos-brain-v1.5
      dockerfile: Dockerfile
    volumes:
      - ./config/brain.yml:/app/brain.yml:ro
      - brain-data:/data
      - /var/run/docker.sock:/var/run/docker.sock
  memory:
    build: { context: ../bos-memory-v1.5 }
    volumes:
      - type: bind
        source: ./seed
        target: /seed
  db:
    image: postgres:16
volumes:
  brain-data: {}
`

// bosLayout writes a BOS-like layout: the compose project in <root>/bos-v1.5 builds from sibling
// folders; an unrelated sibling must not be bundled.
func bosLayout(t *testing.T) string {
	root := t.TempDir()
	put(t, root, "bos-v1.5/docker-compose.yml", bosCompose)
	put(t, root, "bos-v1.5/config/brain.yml", "model: small\n")
	put(t, root, "bos-v1.5/seed/seed.sql", "select 1;\n")
	put(t, root, "bos-v1.5/.env", "CANARY_SECRET=do-not-ship\n")
	put(t, root, "bos-v1.5/.env.example", "CANARY_SECRET=\n")
	put(t, root, "BOS-SalesOps/Dockerfile", "FROM node:22\n")
	put(t, root, "BOS-SalesOps/src/index.js", "console.log(1)\n")
	put(t, root, "BOS-SalesOps/node_modules/left-pad/index.js", "junk\n")
	put(t, root, "BOS-SalesOps/.git/HEAD", "ref: refs/heads/main\n")
	put(t, root, "BOS-SalesOps/.env.local", "TOKEN=do-not-ship\n")
	put(t, root, "BOS-SalesOps/demo.mp4", "video")
	put(t, root, "bos-brain-v1.5/Dockerfile", "FROM python:3.13\n")
	put(t, root, "bos-brain-v1.5/app/__pycache__/x.pyc", "junk")
	put(t, root, "bos-brain-v1.5/.venv/bin/python", "junk")
	put(t, root, "bos-brain-v1.5/app/main.py", "print('ok')\n")
	put(t, root, "bos-memory-v1.5/Dockerfile", "FROM python:3.13\n")
	put(t, root, "bos-memory-v1.5/dist/out.js", "junk")
	put(t, root, "unrelated/notes.txt", "not part of the stack\n")
	return root
}

func tarEntries(t *testing.T, b []byte) map[string]string {
	t.Helper()
	gz, err := gzip.NewReader(bytes.NewReader(b))
	if err != nil {
		t.Fatal(err)
	}
	tr := tar.NewReader(gz)
	out := map[string]string{}
	for {
		h, err := tr.Next()
		if errors.Is(err, io.EOF) {
			return out
		}
		if err != nil {
			t.Fatal(err)
		}
		c, _ := io.ReadAll(tr)
		out[h.Name] = string(c)
	}
}

func TestBundleLayoutBOSSiblings(t *testing.T) {
	root := bosLayout(t)
	got, includes, workdir, err := BundleLayout(filepath.Join(root, "bos-v1.5"), []string{"docker-compose.yml"})
	if err != nil {
		t.Fatal(err)
	}
	want, _ := filepath.EvalSymlinks(root)
	if got != want {
		t.Errorf("root = %s, want %s", got, want)
	}
	if wantInc := []string{"BOS-SalesOps", "bos-brain-v1.5", "bos-memory-v1.5", "bos-v1.5"}; !reflect.DeepEqual(includes, wantInc) {
		t.Errorf("includes = %v, want %v (only the stack's folders; bind mounts inside the repo are covered)", includes, wantInc)
	}
	if workdir != "bos-v1.5" {
		t.Errorf("workdir = %q, want bos-v1.5", workdir)
	}
}

func TestBundleLayoutSingleRepo(t *testing.T) {
	repo := t.TempDir()
	put(t, repo, "docker-compose.yml", "services:\n  web:\n    build: .\n    volumes: ['./nginx.conf:/etc/nginx/nginx.conf']\n")
	put(t, repo, "nginx.conf", "events {}\n")
	root, includes, workdir, err := BundleLayout(repo, []string{"docker-compose.yml"})
	if err != nil {
		t.Fatal(err)
	}
	want, _ := filepath.EvalSymlinks(repo)
	if root != want || !reflect.DeepEqual(includes, []string{"."}) || workdir != "." {
		t.Errorf("got root=%s includes=%v workdir=%q; want the repository itself", root, includes, workdir)
	}
}

func packBOS(t *testing.T, root string) (*Bundle, map[string]string) {
	t.Helper()
	b := &Builder{Cfg: &config.Config{}, RepoDir: filepath.Join(root, "bos-v1.5")}
	path := filepath.Join(t.TempDir(), "bundle.tar.gz")
	bd, err := b.PackBundle(&spec.Spec{App: "bos", Environment: "dev"}, []string{"docker-compose.yml"}, path)
	if err != nil {
		t.Fatal(err)
	}
	st, err := os.Stat(path)
	if err != nil {
		t.Fatal(err)
	}
	if st.Mode().Perm() != 0o600 {
		t.Errorf("bundle file mode = %v, want 0600", st.Mode().Perm())
	}
	raw, _ := os.ReadFile(path)
	return bd, tarEntries(t, raw)
}

func TestBundleExclusions(t *testing.T) {
	root := bosLayout(t)
	big, err := os.Create(filepath.Join(root, "bos-brain-v1.5", "weights.bin"))
	if err != nil {
		t.Fatal(err)
	}
	if err := big.Truncate(21 << 20); err != nil { // sparse: larger than the 20 MB file limit
		t.Fatal(err)
	}
	big.Close()
	bd, entries := packBOS(t, root)
	for _, name := range []string{"bos-v1.5/docker-compose.yml", "bos-v1.5/.env.example", "bos-v1.5/config/brain.yml",
		"BOS-SalesOps/src/index.js", "bos-brain-v1.5/app/main.py", "bos-memory-v1.5/Dockerfile"} {
		if _, ok := entries[name]; !ok {
			t.Errorf("%s missing from the bundle", name)
		}
	}
	for name := range entries {
		for _, bad := range []string{"node_modules", ".git/", "__pycache__", ".venv", "dist/", "unrelated", ".mp4", "weights.bin"} {
			if strings.Contains(name, bad) {
				t.Errorf("%s must be excluded (%s)", name, bad)
			}
		}
		if base := filepath.Base(name); base == ".env" || base == ".env.local" {
			t.Errorf("secrets file %s must never be bundled", name)
		}
		if strings.Contains(entries[name], "do-not-ship") {
			t.Errorf("secret content shipped in %s", name)
		}
	}
	if entries[WorkdirMarker] != "bos-v1.5\n" {
		t.Errorf("compose directory marker = %q, want bos-v1.5", entries[WorkdirMarker])
	}
	if bd.Files != 9 { // compose, config, seed, .env.example and five sibling sources
		t.Errorf("files = %d, want 9", bd.Files)
	}
	joined := strings.Join(bd.Excluded, "\n")
	if !strings.Contains(joined, "weights.bin (larger than 20 MB)") || !strings.Contains(joined, "bos-v1.5/.env (environment file") {
		t.Errorf("notable exclusions not reported: %v", bd.Excluded)
	}
}

func TestBundleDeterministic(t *testing.T) {
	a := bosLayout(t)
	b := bosLayout(t) // same content, different absolute path
	old := time.Date(2020, 1, 2, 3, 4, 5, 0, time.UTC)
	if err := os.Chtimes(filepath.Join(b, "BOS-SalesOps", "src", "index.js"), old, old); err != nil {
		t.Fatal(err)
	}
	b1, _ := packBOS(t, a)
	b2, _ := packBOS(t, a)
	b3, _ := packBOS(t, b)
	if b1.SHA256 != b2.SHA256 || b1.SHA256 != b3.SHA256 {
		t.Errorf("same content must give the same hash: %s %s %s", b1.SHA256, b2.SHA256, b3.SHA256)
	}
	if b1.Key != "bundles/bos/dev/"+b1.SHA256[:16]+".tar.gz" {
		t.Errorf("key = %s", b1.Key)
	}
	put(t, b, "BOS-SalesOps/src/index.js", "console.log(2)\n")
	if b4, _ := packBOS(t, b); b4.SHA256 == b1.SHA256 {
		t.Error("changed content must change the hash")
	}
}

func TestBundleTooLarge(t *testing.T) {
	repo := t.TempDir()
	put(t, repo, "docker-compose.yml", "services:\n  web:\n    build: .\n")
	noise := make([]byte, 64<<10)
	_, _ = rand.Read(noise) // incompressible
	put(t, repo, "blob.bin", string(noise))
	b := &Builder{Cfg: &config.Config{}, RepoDir: repo, MaxBundleBytes: 16 << 10}
	path := filepath.Join(t.TempDir(), "bundle.tar.gz")
	_, err := b.PackBundle(&spec.Spec{App: "x", Environment: "dev"}, []string{"docker-compose.yml"}, path)
	if !errors.Is(err, ErrBundleTooLarge) {
		t.Fatalf("want ErrBundleTooLarge, got %v", err)
	}
	if _, statErr := os.Stat(path); statErr == nil {
		t.Error("a partial bundle must be removed")
	}
}

type fakeAWS struct {
	calls []execx.Cmd
	fail  func(c execx.Cmd) error
	out   func(c execx.Cmd) string
}

func (f *fakeAWS) run(ctx context.Context, c execx.Cmd) (execx.Result, error) {
	f.calls = append(f.calls, c)
	var res execx.Result
	if f.out != nil {
		res.Stdout = f.out(c)
	}
	if f.fail != nil {
		return res, f.fail(c)
	}
	return res, nil
}

func (f *fakeAWS) has(words ...string) bool {
	for _, c := range f.calls {
		if strings.Contains(strings.Join(c.Args, " "), strings.Join(words, " ")) {
			return true
		}
	}
	return false
}

func awsCfg() *config.Config {
	c := &config.Config{}
	c.Targets.AWS.Region = "us-east-1"
	return c
}

func TestUploadBundleSkippedWhenObjectExists(t *testing.T) {
	path := filepath.Join(t.TempDir(), "bundle.tar.gz")
	put(t, filepath.Dir(path), "bundle.tar.gz", "x")
	f := &fakeAWS{} // head-object succeeds
	b := &Builder{Cfg: awsCfg(), Run: f.run}
	bd := &Bundle{Key: "bundles/bos/dev/0123456789abcdef.tar.gz", Path: path}
	if err := b.UploadBundle(context.Background(), bd, "shop-bundle"); err != nil {
		t.Fatal(err)
	}
	if !bd.Uploaded || !bd.Existed || f.has("s3", "cp") {
		t.Errorf("existing object: upload must be skipped (calls %v)", f.calls)
	}
	if _, err := os.Stat(path); err == nil {
		t.Error("local bundle should be removed once the object is in the bucket")
	}
}

func TestUploadBundleUploadsWhenMissing(t *testing.T) {
	path := filepath.Join(t.TempDir(), "bundle.tar.gz")
	put(t, filepath.Dir(path), "bundle.tar.gz", "x")
	f := &fakeAWS{fail: func(c execx.Cmd) error {
		if c.Args[0] == "s3api" && c.Args[1] == "head-object" {
			return errors.New("aws s3api failed (exit 254): Not Found")
		}
		return nil
	}}
	b := &Builder{Cfg: awsCfg(), Run: f.run, Env: []string{"AWS_PROFILE=sandbox"}}
	bd := &Bundle{Key: "bundles/bos/dev/0123456789abcdef.tar.gz", Path: path}
	if err := b.UploadBundle(context.Background(), bd, "shop-bundle"); err != nil {
		t.Fatal(err)
	}
	if !f.has("s3", "cp", path, "s3://shop-bundle/bundles/bos/dev/0123456789abcdef.tar.gz") || !bd.Uploaded || bd.Existed {
		t.Errorf("missing object must be uploaded: %v", f.calls)
	}
	last := f.calls[len(f.calls)-1]
	if !strings.Contains(strings.Join(last.Env, " "), "AWS_PROFILE=sandbox") || !strings.Contains(strings.Join(last.Args, " "), "--region us-east-1") {
		t.Errorf("upload must honour the AWS profile and region: %+v", last)
	}
}

func TestWriteAllVarsBundleKey(t *testing.T) {
	path := filepath.Join(t.TempDir(), "images.tfvars.json")
	if err := WriteAllVars(path, nil, nil, &Bundle{Key: "bundles/bos/dev/0123456789abcdef.tar.gz", Workdir: "bos-v1.5"}); err != nil {
		t.Fatal(err)
	}
	raw, _ := os.ReadFile(path)
	var v map[string]any
	if err := json.Unmarshal(raw, &v); err != nil {
		t.Fatal(err)
	}
	if v["bundle_key"] != "bundles/bos/dev/0123456789abcdef.tar.gz" {
		t.Errorf("bundle_key not written: %s", raw)
	}
	if _, ok := v["images"]; !ok {
		t.Errorf("images must stay in the var file: %s", raw)
	}
	for _, k := range []string{"bundle_bucket", "compose_workdir"} {
		if _, ok := v[k]; ok {
			t.Errorf("%s must not be written (main.tf may declare only bundle_key)", k)
		}
	}
}

func TestBundleBucketFromPlan(t *testing.T) {
	plan := `{
	  "planned_values": {"root_module": {"child_modules": [
	    {"address": "module.network", "resources": []},
	    {"address": "module.bundle", "resources": [{"type": "aws_s3_bucket", "values": {"bucket": "shop-bundle"}}]}
	  ]}},
	  "configuration": {"root_module": {"module_calls": {
	    "bundle": {"source": "../../modules/aws/s3-bucket", "expressions": {}},
	    "host": {"source": "../../modules/aws/ec2-compose-host", "expressions": {
	      "bundle_bucket": {"references": ["module.bundle.bucket_name", "module.bundle"]}}}
	  }}}
	}`
	got, err := BundleBucketFromPlan([]byte(plan))
	if err != nil || got != "shop-bundle" {
		t.Fatalf("got %q, %v", got, err)
	}
	literal := `{"configuration": {"root_module": {"module_calls": {"host": {"source": "../../modules/aws/ec2-compose-host/",
	  "expressions": {"bundle_bucket": {"constant_value": "fixed-bucket"}}}}}}}`
	if got, err := BundleBucketFromPlan([]byte(literal)); err != nil || got != "fixed-bucket" {
		t.Errorf("literal: got %q, %v", got, err)
	}
	if _, err := BundleBucketFromPlan([]byte(`{"configuration": {"root_module": {"module_calls": {}}}}`)); err == nil {
		t.Error("a plan without a compose host must fail")
	}
}

func TestComposeHost(t *testing.T) {
	s := &spec.Spec{Target: spec.Target{Runtime: "serverless-container"}, Services: []spec.Service{{Name: "a"}}}
	if ComposeHost(s) {
		t.Error("serverless-container is not compose-host")
	}
	s.Target.Runtime = ComposeHostRuntime
	if !ComposeHost(s) {
		t.Error("target runtime compose-host")
	}
}

// The real BOS compose file names its sibling folders through variables with defaults
// (${SALESOPS_DIR:-../BOS-SalesOps}/src) and an additional build context; both must be bundled.
func TestBundleLayoutResolvesComposeDefaultsAndAdditionalContexts(t *testing.T) {
	root := t.TempDir()
	put(t, root, "bos-v1.5/docker-compose.yml", `services:
  salesops:
    build:
      context: ${SALESOPS_DIR:-../BOS-SalesOps}/src
  brain:
    build: ${BRAIN_DIR-../bos-brain-v1.5}/engines
  mission-control:
    build:
      context: ./docker/mission-control
      additional_contexts:
        mc: ${MC_DIR:-../BOS-SalesOps-mc}/mission_control
  unset:
    build: ${NO_DEFAULT}/x
`)
	put(t, root, "bos-v1.5/docker/mission-control/Dockerfile", "FROM caddy\n")
	put(t, root, "BOS-SalesOps/src/Dockerfile", "FROM python\n")
	put(t, root, "bos-brain-v1.5/engines/Dockerfile", "FROM python\n")
	put(t, root, "BOS-SalesOps-mc/mission_control/package.json", "{}\n")
	got, includes, workdir, err := BundleLayout(filepath.Join(root, "bos-v1.5"), []string{"docker-compose.yml"})
	if err != nil {
		t.Fatal(err)
	}
	want, _ := filepath.EvalSymlinks(root)
	if got != want || workdir != "bos-v1.5" {
		t.Errorf("root %s workdir %s, want %s and bos-v1.5", got, workdir, want)
	}
	wantInc := []string{"BOS-SalesOps-mc/mission_control", "BOS-SalesOps/src", "bos-brain-v1.5/engines", "bos-v1.5"} // all exist in this fixture
	if !reflect.DeepEqual(includes, wantInc) {
		t.Errorf("includes = %v, want %v", includes, wantInc)
	}
	if composeDefault("${A:-x}/y") != "x/y" || composeDefault("${A-x}") != "x" || composeDefault("${A}") != "${A}" {
		t.Error("composeDefault")
	}
}

func TestBundleLayoutFollowsAnchorsAndSkipsMissingDefaults(t *testing.T) {
	root := t.TempDir()
	put(t, root, "app/docker-compose.yml", `x-build: &b
  context: ${SVC_DIR:-../svc}/src
services:
  api:
    build: *b
  ui:
    build:
      context: .
      additional_contexts:
        mc: ${MC_DIR:-../missing-default}/ui
`)
	put(t, root, "app/docker-compose.override.yml", "services: {}\n")
	put(t, root, "svc/src/Dockerfile", "FROM python\n")
	_, includes, _, err := BundleLayout(filepath.Join(root, "app"), []string{"docker-compose.yml"})
	if err != nil {
		t.Fatal(err)
	}
	if want := []string{"app", "svc/src"}; !reflect.DeepEqual(includes, want) {
		t.Errorf("includes = %v, want %v (anchor followed, missing default skipped)", includes, want)
	}
}
