package spec

import (
	"os"
	"path/filepath"
	"strconv"
	"sync/atomic"
	"testing"
)

// FuzzLoadValidate: any deploy.yaml, however malformed, is decoded and validated without a
// panic, and a spec that validates has an app name that follows the DNS-name rule.
func FuzzLoadValidate(f *testing.F) {
	files, _ := filepath.Glob(filepath.Join("..", "..", "deployments", "*", "deploy.yaml"))
	for _, p := range files {
		if b, err := os.ReadFile(p); err == nil { // #nosec G304 -- test seeds from the repository
			f.Add(b)
		}
	}
	for _, s := range []string{
		"",
		"apiVersion: infra-pilot/v1\napp: shop\nenvironment: dev\ntarget: {cloud: aws}\nservices: [{name: web, image: nginx, port: 80, public: true}]\n",
		"app: [1, 2]\n",
		"services:\n  - name: web\n    env: {DB_PASSWORD: \"secret:db\", URL: \"datastore:db.url\"}\n    depends_on: [web]\n",
		"datastores: [{name: db, engine: postgres}]\nresources: [{name: q, type: queue}]\n",
		"unknown_field: 1\n",
		"&a [*a]\n",
		"services: [{name: f, runtime: function, handler: \"\", memory: -1, timeout: 99999}]\n",
	} {
		f.Add([]byte(s))
	}
	dir := f.TempDir()
	var n atomic.Int64
	f.Fuzz(func(t *testing.T, b []byte) {
		p := filepath.Join(dir, strconv.FormatInt(n.Add(1), 10)+".yaml")
		if err := os.WriteFile(p, b, 0o600); err != nil {
			t.Skip(err)
		}
		defer os.Remove(p)
		s, err := Load(p)
		if err != nil {
			return
		}
		if s.Validate() == nil && !dnsName.MatchString(s.App) {
			t.Fatalf("valid spec with app %q", s.App)
		}
		_ = s.RuntimesUsed()
		for _, sv := range s.Services {
			_ = s.EffectiveRuntime(sv)
			_ = s.RegistryImage(sv)
		}
	})
}
