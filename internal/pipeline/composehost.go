package pipeline

// Single-click compose-host and static deployments (AWS):
//
//	build stage (before plan)     packBundle: deterministic tar.gz of the app -> bundle_key tfvar
//	after approval, before apply  ensureStackSettings: missing SSM parameters under /<app>/
//	                              uploadBundle(before): upload when the bundle bucket already exists
//	after apply, before verify    uploadBundle(after): first deploy, the bucket exists now (the
//	                              host's first boot waits for the object)
//	                              publishStaticSites: aws s3 sync --delete + CloudFront invalidation

import (
	"context"
	"encoding/json"
	"fmt"
	"os"
	"path/filepath"
	"strings"

	"infra-pilot/internal/build"
	"infra-pilot/internal/spec"
)

// builderFor returns a Builder for the steps that run outside the image build (a variable for tests).
var builderFor = func(p *P, repo string) *build.Builder {
	return &build.Builder{Cfg: p.Cfg, RepoDir: repo, Env: p.ExecEnv(), DeployDir: p.DeployDir(), Cloud: "aws"}
}

// packBundle packages a compose-host app (the repository plus the sibling folders its compose files
// build from) into the run directory; its content-addressed key becomes the bundle_key variable.
func (p *P) packBundle(s *spec.Spec, r *Run, b *build.Builder) (*build.Bundle, error) {
	p.step("compose-host source bundle (deterministic tar.gz, key bundles/%s/%s/<sha256>.tar.gz)", s.App, s.Environment)
	bd, err := b.PackBundle(s, s.Target.ComposeFiles, filepath.Join(p.RunDir(r.ID), "bundle.tar.gz"))
	if err != nil {
		return nil, err
	}
	fmt.Fprintf(p.Out, "    %d files, %d bytes, sha256 %s\n", bd.Files, bd.Bytes, bd.SHA256)
	fmt.Fprintf(p.Out, "    root %s (includes %s), compose dir %s\n", bd.Root, strings.Join(bd.Includes, ", "), bd.Workdir)
	for _, x := range bd.Excluded {
		fmt.Fprintf(p.Out, "    left out: %s\n", x)
	}
	return bd, nil
}

// uploadBundle uploads the run's bundle to the bucket the plan gives the compose host. Before apply
// it uploads only when the bucket already exists (a first deploy creates it during the apply).
func (p *P) uploadBundle(ctx context.Context, r *Run, beforeApply bool) error {
	bd := r.Bundle
	if bd == nil || bd.Uploaded {
		return nil
	}
	pj, err := os.ReadFile(filepath.Join(p.RunDir(r.ID), "plan.json")) // #nosec G304 -- plan of the run directory
	if err != nil {
		return err
	}
	bucket, err := build.BundleBucketFromPlan(pj)
	if err != nil {
		return err
	}
	b := builderFor(p, r.Repo)
	if beforeApply && !b.BucketExists(ctx, bucket) {
		p.step("compose-host source bundle: bucket %s is created by this apply; uploading right after it", bucket)
		return nil
	}
	p.step("compose-host source bundle -> s3://%s/%s", bucket, bd.Key)
	if err := b.UploadBundle(ctx, bd, bucket); err != nil {
		return err
	}
	if bd.Existed {
		fmt.Fprintln(p.Out, "    already in the bucket (same content): upload skipped")
	}
	return p.save(r)
}

// ensureStackSettings creates the missing SSM parameters the compose host builds its .env from
// (generated SecureString secrets, String settings). Only names are printed.
func (p *P) ensureStackSettings(ctx context.Context, s *spec.Spec, r *Run) error {
	name := build.ComposeHostName(s)
	p.step("compose-host stack settings: SSM parameters under /%s/ (missing ones created, existing kept)", name)
	rep, err := builderFor(p, r.Repo).EnsureParameters(ctx, s, name)
	r.Settings = rep
	if rep != nil {
		fmt.Fprintf(p.Out, "    created %d: %s\n    kept %d: %s\n", len(rep.Created), strings.Join(rep.Created, ", "), len(rep.Existing), strings.Join(rep.Existing, ", "))
		for _, sk := range rep.Skipped {
			fmt.Fprintf(p.Out, "    not set (create it if the stack needs it): %s\n", sk)
		}
	}
	return err
}

// publishStaticSites uploads each site of the `static_sites` output and invalidates its CDN.
func (p *P) publishStaticSites(ctx context.Context, s *spec.Spec, r *Run) error {
	outs, err := p.tf(nil).Output(ctx)
	if err != nil {
		return err
	}
	return p.syncStaticSites(ctx, r, outs)
}

func (p *P) syncStaticSites(ctx context.Context, r *Run, outs map[string]json.RawMessage) error {
	sites, err := build.StaticSites(outs["static_sites"])
	if err != nil {
		return err
	}
	if len(sites) == 0 {
		p.step("static sites: no static_sites output, nothing to upload")
		return nil
	}
	log, _ := os.OpenFile(filepath.Join(p.RunDir(r.ID), "build.log"), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600) // #nosec G304 -- log of the run directory created by newRun
	defer log.Close()
	b := builderFor(p, r.Repo)
	b.Log = log
	for _, site := range sites {
		inv := ""
		if site.DistributionID != "" {
			inv = ", then invalidate CloudFront " + site.DistributionID
		}
		p.step("static site %s: sync %s -> s3://%s/ (--delete)%s", site.Service, site.Source, site.Bucket, inv)
		if err := b.SyncStatic(ctx, site); err != nil {
			return err
		}
	}
	return nil
}
