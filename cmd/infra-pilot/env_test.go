package main

import (
	"os"
	"path/filepath"
	"testing"

	"infra-pilot/internal/config"
	"infra-pilot/internal/spec"
)

func TestResolveEnvNamesDeployments(t *testing.T) {
	root := t.TempDir()
	c := &config.Config{Root: root}
	cases := []struct{ app, env, wantApp, wantEnv string }{
		{"shop", "dev", "shop", "dev"},                         // deploy default: unchanged
		{"shop", "", "shop", "dev"},                            // without --env and no saved spec: the name as given, dev
		{"shop", "staging", "shop-staging", "staging"},         // deploy/destroy --env staging
		{"shop-staging", "staging", "shop-staging", "staging"}, // already the deployment name
	}
	for _, tc := range cases {
		o := &opts{app: tc.app, env: tc.env}
		if err := o.resolveEnv(c); err != nil {
			t.Fatal(err)
		}
		if o.app != tc.wantApp || o.env != tc.wantEnv {
			t.Errorf("%s --env %q -> %s/%s, want %s/%s", tc.app, tc.env, o.app, o.env, tc.wantApp, tc.wantEnv)
		}
	}
	if err := (&opts{app: "shop", env: "prodd"}).resolveEnv(c); err == nil {
		t.Error("an environment without a profile must be refused")
	}
	// `deploy shop-staging` (default --env dev) keeps the environment of its deploy.yaml.
	dir := filepath.Join(root, "deployments", "shop-staging")
	_ = os.MkdirAll(dir, 0o755)
	s := &spec.Spec{APIVersion: spec.APIVersion, App: "shop-staging", Environment: "staging"}
	if err := s.Save(filepath.Join(dir, "deploy.yaml")); err != nil {
		t.Fatal(err)
	}
	o := &opts{app: "shop-staging", env: "dev"}
	if err := o.resolveEnv(c); err != nil || o.app != "shop-staging" || o.env != "staging" {
		t.Errorf("existing staging deployment: %s/%s %v", o.app, o.env, err)
	}
}

// A new deployment without --env (and no saved spec) is dev; an empty environment fails validation.
func TestResolveEnvDefaultsNewAppToDev(t *testing.T) {
	c := &config.Config{Root: t.TempDir()}
	o := &opts{app: "brand-new"}
	if err := o.resolveEnv(c); err != nil || o.env != config.DefaultEnvironment || o.app != "brand-new" {
		t.Fatalf("got app=%s env=%q err=%v", o.app, o.env, err)
	}
}
