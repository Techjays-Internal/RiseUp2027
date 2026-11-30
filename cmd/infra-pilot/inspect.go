package main

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"text/tabwriter"

	"github.com/spf13/cobra"

	"infra-pilot/internal/approval"
	"infra-pilot/internal/generate"
	"infra-pilot/internal/memory"
	"infra-pilot/internal/registry"
	"infra-pilot/internal/report"
	"infra-pilot/internal/spec"
)

// openReport opens an HTML report in the default web browser (replaced in tests).
var openReport = report.Open

func showCmd(o *opts) *cobra.Command {
	var section string
	var open, regenerate bool
	cmd := &cobra.Command{
		Use:   "show [app]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Show what the agent planned: summary, plan, controls, AI review, Terraform code, spec (terminal or browser)",
		Long: `Show a run for review before approving it.

  infra-pilot show shop                        summary in the terminal
  infra-pilot show shop --section plan         the full terraform plan
  infra-pilot show shop --section code         the Terraform the agent wrote
  infra-pilot show shop --open                 the full HTML report in your default web browser
  infra-pilot show shop --regenerate-report    rebuild review.html and plan.txt for the run

The app may also be given with --app. --open uses the default web browser (on macOS the
handler of https links), not the default app for .html files.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, _, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			r, err := p.LoadRun(o.run)
			if err != nil {
				return err
			}
			s, _ := spec.Load(p.SpecPath()) // shown even if it no longer validates
			path := p.ReportPath(r.ID)
			if regenerate {
				if path, err = p.WriteReport(cmd.Context(), r, s); err != nil {
					return err
				}
				fmt.Fprintf(cmd.OutOrStdout(), "report: %s\nplan:   %s\n", path, p.RunDir(r.ID)+"/plan.txt")
				if !open {
					return nil
				}
			}
			if open {
				if _, statErr := os.Stat(path); statErr != nil {
					if path, err = report.Write(p.RunDir(r.ID), p.ReportInput(r, s)); err != nil {
						return err
					}
				}
				fmt.Fprintf(cmd.OutOrStdout(), "opening %s in your browser\n", path)
				return openReport(path)
			}
			text, err := report.Text(p.ReportInput(r, s), section)
			if err != nil {
				return err
			}
			return report.Page(text, cmd.OutOrStdout(), approval.IsTerminal(os.Stdout))
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&o.run, "run", "", "run id (default: latest)")
	cmd.Flags().StringVar(&section, "section", "summary", "summary | plan | controls | review | code | spec | all")
	cmd.Flags().BoolVar(&open, "open", false, "open the full HTML report in the default browser")
	cmd.Flags().BoolVar(&regenerate, "regenerate-report", false, "rebuild review.html and plan.txt for the run")
	return cmd
}

func statusCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "status [repo-path | app-name]",
		Args:  cobra.MaximumNArgs(1),
		Short: "Show the latest run for an application",
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, _, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			r, err := p.LoadRun(o.run)
			if err != nil {
				return err
			}
			w := cmd.OutOrStdout()
			fmt.Fprintf(w, "%s  run %s (%s, %s)\noutcome: %s\n", r.App, r.ID, r.Kind, r.Environment, r.Outcome)
			for _, s := range r.Stages {
				fmt.Fprintf(w, "  %-9s %-8s %s\n", s.Name, s.Status, s.Detail)
			}
			if r.Approval != nil {
				fmt.Fprintf(w, "approved by %s at %s\n", r.Approval.Approver, r.Approval.ApprovedAt.Format("2006-01-02 15:04 MST"))
			}
			return nil
		},
	}
	appFlags(cmd, o, false)
	cmd.Flags().StringVar(&o.run, "run", "", "run id (default: latest)")
	return cmd
}

// lessonsCmd manages the agent's experience memory.
func lessonsCmd(o *opts) *cobra.Command {
	root := &cobra.Command{
		Use:   "lessons",
		Short: "Review what the agent has learned: list, show, approve, retire or add lessons",
		Long: `The agent records each run's events (repairs, remediations, diagnoses, outcomes and your
corrections to deploy.yaml) and distils them into candidate lessons. Candidates are used in
prompts only after they are confirmed by successful runs (memory.promote_after) or approved here.
Lessons are guidance only; they never override the guard, policies, gates or human approval.`,
	}
	open := func(cmd *cobra.Command) (memory.Store, error) {
		c, err := o.load()
		if err != nil {
			return nil, err
		}
		return memory.Open(cmd.Context(), c.MemoryURL())
	}
	var status, tag string
	list := &cobra.Command{
		Use:   "list",
		Short: "List lessons (default: candidate and active)",
		RunE: func(cmd *cobra.Command, _ []string) error {
			st, err := open(cmd)
			if err != nil {
				return err
			}
			defer st.Close()
			q := memory.Query{Status: []string{memory.StatusCandidate, memory.StatusActive}}
			if status != "" {
				q.Status = strings.Split(status, ",")
			}
			if tag != "" {
				q.Tags = strings.Split(tag, ",")
			}
			ls, err := st.Lessons(cmd.Context(), q)
			if err != nil {
				return err
			}
			if len(ls) == 0 {
				fmt.Fprintln(cmd.OutOrStdout(), "No lessons yet. They are learned from runs that needed repairs, remediation or your corrections.")
				return nil
			}
			w := tabwriter.NewWriter(cmd.OutOrStdout(), 0, 2, 2, ' ', 0)
			fmt.Fprintln(w, "ID\tSTATUS\tSTAGE\tRUNS\tSOURCE\tGUIDANCE")
			for _, l := range ls {
				g := l.Guidance
				if len(g) > 90 {
					g = g[:90] + "…"
				}
				fmt.Fprintf(w, "%s\t%s\t%s\t%d\t%s\t%s\n", l.ID, l.Status, l.Stage, l.SuccessCount, l.Source, g)
			}
			return w.Flush()
		},
	}
	list.Flags().StringVar(&status, "status", "", "comma-separated: candidate,active,retired")
	list.Flags().StringVar(&tag, "tag", "", "comma-separated tags, e.g. lang:python,engine:postgres")

	byID := func(use, short string, fn func(ctx context.Context, st memory.Store, id string, cmd *cobra.Command) error) *cobra.Command {
		return &cobra.Command{Use: use + " <lesson-id>", Short: short, Args: cobra.ExactArgs(1),
			RunE: func(cmd *cobra.Command, args []string) error {
				st, err := open(cmd)
				if err != nil {
					return err
				}
				defer st.Close()
				return fn(cmd.Context(), st, args[0], cmd)
			}}
	}
	show := byID("show", "Show a lesson with its tags and evidence", func(ctx context.Context, st memory.Store, id string, cmd *cobra.Command) error {
		ls, err := st.Lessons(ctx, memory.Query{IDs: []string{id}})
		if err != nil {
			return err
		}
		if len(ls) == 0 {
			return fmt.Errorf("lesson %s not found", id)
		}
		l := ls[0]
		fmt.Fprintf(cmd.OutOrStdout(), "%s  [%s, %s, stage %s]\n%s\n\ntags:     %s\nruns:     %d successful\nevidence: %s\nupdated:  %s\n",
			l.ID, l.Status, l.Source, l.Stage, l.Guidance, strings.Join(l.Tags, ", "), l.SuccessCount, strings.Join(l.Evidence, ", "), l.Updated.Format("2006-01-02 15:04 MST"))
		return nil
	})
	approve := byID("approve", "Approve a candidate lesson so the agent uses it (engineer-verified)", func(ctx context.Context, st memory.Store, id string, cmd *cobra.Command) error {
		if err := st.Promote(ctx, id); err != nil {
			return err
		}
		fmt.Fprintf(cmd.OutOrStdout(), "%s is now active and will be used in prompts.\n", id)
		return nil
	})
	retire := byID("retire", "Retire a lesson so it is no longer used", func(ctx context.Context, st memory.Store, id string, cmd *cobra.Command) error {
		if err := st.Retire(ctx, id); err != nil {
			return err
		}
		fmt.Fprintf(cmd.OutOrStdout(), "%s retired.\n", id)
		return nil
	})
	var addTags, addStage string
	add := &cobra.Command{
		Use:   "add <guidance>",
		Short: "Teach the agent a lesson directly (active immediately, source: human)",
		Args:  cobra.ExactArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			tags := memory.NormTags(strings.Split(addTags, ","))
			if len(tags) == 0 {
				return fmt.Errorf("--tags is required (kind:value, e.g. lang:python,engine:postgres)")
			}
			if !memory.SafeGuidance(args[0]) {
				return fmt.Errorf("lessons cannot weaken controls (accepted risks, skipping gates/approval, removing encryption)")
			}
			st, err := open(cmd)
			if err != nil {
				return err
			}
			defer st.Close()
			l := memory.Lesson{Tags: tags, Stage: addStage, Guidance: memory.Redact(args[0], 400), Status: memory.StatusActive, Source: memory.SourceHuman}
			l.ID = memory.LessonID(l.Guidance, l.Tags)
			if err := st.Upsert(cmd.Context(), l); err != nil {
				return err
			}
			fmt.Fprintf(cmd.OutOrStdout(), "added %s (active)\n", l.ID)
			return nil
		},
	}
	add.Flags().StringVar(&addTags, "tags", "", "comma-separated tags (required)")
	add.Flags().StringVar(&addStage, "stage", "any", "spec | generate | remediate | any")
	root.AddCommand(list, show, approve, retire, add)
	return root
}

// sourcesCmd groups commands about where generated Terraform comes from.
func sourcesCmd(o *opts) *cobra.Command {
	root := &cobra.Command{
		Use:   "sources",
		Short: "Inspect the external sources (registry modules, providers) a deployment uses",
	}
	check := &cobra.Command{
		Use:   "check",
		Short: "List newer versions of pinned registry modules and providers (upgrading is a normal plan + approval)",
		RunE: func(cmd *cobra.Command, _ []string) error {
			p, c, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			w := cmd.OutOrStdout()
			tfDir := p.TFDir()
			mainTF, err := os.ReadFile(filepath.Join(tfDir, "main.tf"))
			if err != nil {
				return fmt.Errorf("no generated Terraform for %s: %w", p.App, err)
			}
			reg := registry.New(generate.CacheDir(c))
			ctx := cmd.Context()
			upToDate := true

			fmt.Fprintf(w, "Sources for %s\n\nTier 1  internal module library: versioned with this repository (no external drift)\n", p.App)
			mods := generate.RegistryModules(mainTF, c.RegistryAllowlist())
			if len(mods) == 0 {
				fmt.Fprintln(w, "Tier 2  registry modules: none")
			}
			for _, m := range mods {
				ref, pinned, _ := strings.Cut(m, "@")
				latest, err := reg.Module(ctx, ref, "")
				if err != nil {
					fmt.Fprintf(w, "Tier 2  %-40s pinned %-10s  check failed: %v\n", ref, pinned, err)
					continue
				}
				newer := registry.NewerVersions(latest.Versions, pinned)
				if len(newer) == 0 {
					fmt.Fprintf(w, "Tier 2  %-40s pinned %-10s  up to date\n", ref, pinned)
					continue
				}
				upToDate = false
				fmt.Fprintf(w, "Tier 2  %-40s pinned %-10s  %d newer (latest %s)  https://registry.terraform.io/modules/%s/%s\n",
					ref, pinned, len(newer), latest.Version, ref, latest.Version)
			}
			custom, _ := generate.ReadCustom(tfDir)
			if t := generate.Tiers("", custom, nil); len(t) > 0 {
				fmt.Fprintf(w, "Tier 3  %d raw resource(s) in custom.tf, validated against the provider schema at plan time\n", len(t))
			}

			lock, err := os.ReadFile(filepath.Join(tfDir, ".terraform.lock.hcl"))
			if err != nil {
				fmt.Fprintln(w, "\nProviders: no lock file yet (run plan first)")
			} else {
				fmt.Fprintln(w, "\nProviders (from .terraform.lock.hcl)")
				for _, pv := range lockedProviders(string(lock)) {
					latest, err := reg.LatestProvider(ctx, pv.ns, pv.name)
					switch {
					case err != nil:
						fmt.Fprintf(w, "  %-28s locked %-10s  check failed: %v\n", pv.ns+"/"+pv.name, pv.version, err)
					case len(registry.NewerVersions([]string{latest}, pv.version)) > 0:
						upToDate = false
						fmt.Fprintf(w, "  %-28s locked %-10s  newer: %s  https://registry.terraform.io/providers/%s/%s/%s\n", pv.ns+"/"+pv.name, pv.version, latest, pv.ns, pv.name, latest)
					default:
						fmt.Fprintf(w, "  %-28s locked %-10s  up to date\n", pv.ns+"/"+pv.name, pv.version)
					}
				}
			}
			if !upToDate {
				fmt.Fprintln(w, "\nTo upgrade: change the pinned version (or `terraform init -upgrade` for providers), then run `infra-pilot plan`; the change goes through the gates, review and your approval.")
			}
			return nil
		},
	}
	appFlags(check, o, false)
	root.AddCommand(check)
	return root
}

type lockedProvider struct{ ns, name, version string }

var lockRx = regexp.MustCompile(`provider "registry\.(?:terraform|opentofu)\.io/([^/"]+)/([^"]+)" \{\s*version\s*=\s*"([^"]+)"`)

func lockedProviders(lock string) []lockedProvider {
	var out []lockedProvider
	for _, m := range lockRx.FindAllStringSubmatch(lock, -1) {
		out = append(out, lockedProvider{ns: m[1], name: m[2], version: m[3]})
	}
	return out
}
