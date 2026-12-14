package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"text/tabwriter"

	"github.com/spf13/cobra"

	"infra-pilot/internal/config"
	"infra-pilot/internal/guardrails"
	"infra-pilot/internal/runbook"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/triage"
)

// loadGuarded loads the runbook catalogue and the guardrails and checks every runbook against
// them. Triage refuses to start when either is invalid.
func loadGuarded(c *config.Config) (*runbook.Catalogue, *guardrails.Guardrails, error) {
	cat, err := runbook.Load(c.RunbooksDir())
	if err != nil {
		return nil, nil, fmt.Errorf("runbook catalogue: %w", err)
	}
	g, err := guardrails.Load(c.GuardrailsPath())
	if err != nil {
		return nil, nil, err
	}
	if err := g.ValidateCatalogue(cat); err != nil {
		return nil, nil, fmt.Errorf("runbook catalogue vs %s: %w", config.GuardrailsFile, err)
	}
	return cat, g, nil
}

// withRunbookSubcommands adds validate and preview to `infra-pilot runbooks`.
func withRunbookSubcommands(cmd *cobra.Command, o *opts) *cobra.Command {
	cmd.AddCommand(runbooksValidateCmd(o), runbooksPreviewCmd(o))
	return cmd
}

func runbooksValidateCmd(o *opts) *cobra.Command {
	var guardFile string
	cmd := &cobra.Command{
		Use:   "validate [file.yaml ...]",
		Short: "Validate runbooks against the schema and the guardrails (default: the whole catalogue)",
		Long: `validate checks runbooks against the runbook schema (internal/runbook) and the guardrails
(templates/guardrails.yaml): action allowlist, parameter and argument bounds, environments,
blast radius, approval tier and the mandatory rollback. Without arguments it checks the whole
catalogue (runbooks/*.yaml). With files it checks each one, resolving rollback references
against the catalogue plus the given files. It never runs anything.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			c, err := o.load()
			if err != nil {
				return err
			}
			if guardFile == "" {
				guardFile = c.GuardrailsPath()
			}
			return validateRunbooks(cmd.OutOrStdout(), c.RunbooksDir(), guardFile, args)
		},
	}
	cmd.Flags().StringVar(&guardFile, "guardrails", "", "guardrails file (default <root>/"+config.GuardrailsFile+")")
	return cmd
}

// templateSuffix marks a runbook skeleton (templates/runbook.template.yaml).
const templateSuffix = ".template.yaml"

// validateRunbooks prints one line per runbook and returns an error when any is invalid.
func validateRunbooks(w io.Writer, dir, guardFile string, files []string) error {
	g, err := guardrails.Load(guardFile)
	if err != nil {
		return err
	}
	if len(files) == 0 {
		files, _ = filepath.Glob(filepath.Join(dir, "*.yaml"))
		if len(files) == 0 {
			return fmt.Errorf("no runbooks in %s", dir)
		}
	}
	type entry struct {
		file string
		rb   *runbook.Runbook
		err  error
	}
	var entries []entry
	cat := &runbook.Catalogue{}
	if base, err := runbook.Load(dir); err == nil {
		cat.Runbooks = append(cat.Runbooks, base.Runbooks...)
	}
	for _, f := range files {
		raw, err := os.ReadFile(f) // #nosec G304 -- runbook file named by the engineer
		if err != nil {
			entries = append(entries, entry{file: f, err: err})
			continue
		}
		rb, err := runbook.Parse(raw)
		// A skeleton named <x>.template.yaml is exempt from the id == file name rule (it is never
		// loaded into the catalogue); everything else about it is validated.
		if base := filepath.Base(f); err == nil && !strings.HasSuffix(base, templateSuffix) {
			if want := strings.TrimSuffix(base, ".yaml"); rb.ID != want {
				err = fmt.Errorf("id %q must match the file name", rb.ID)
			}
		}
		if rb != nil && cat.Get(rb.ID) == nil {
			cat.Runbooks = append(cat.Runbooks, rb)
		}
		entries = append(entries, entry{file: f, rb: rb, err: err})
	}
	bad := 0
	for _, e := range entries {
		if e.err == nil {
			e.err = g.ValidateRunbook(e.rb, cat)
		}
		if e.err != nil {
			bad++
			fmt.Fprintf(w, "FAIL  %s\n      %v\n", filepath.Base(e.file), e.err)
			continue
		}
		rollback := "none (" + e.rb.Rollback.Reason + ")"
		if e.rb.Rollback.Runbook != "" {
			rollback = e.rb.Rollback.Runbook
		}
		fmt.Fprintf(w, "ok    %-36s risk %-8s tier %-8s rollback %s\n", filepath.Base(e.file), e.rb.Risk, g.TierFor(e.rb.Risk), rollback)
	}
	fmt.Fprintf(w, "\n%d runbook(s) checked against %s: %d ok, %d failed\n", len(entries), guardFile, len(entries)-bad, bad)
	if bad > 0 {
		return errors.New("runbook validation failed")
	}
	return nil
}

func runbooksPreviewCmd(o *opts) *cobra.Command {
	var service, app string
	var params []string
	var asJSON bool
	cmd := &cobra.Command{
		Use:   "preview <runbook-id> [--service S] [--param name=value ...] [--app APP]",
		Args:  cobra.ExactArgs(1),
		Short: "Dry run: print the exact commands a runbook would run, without running anything",
		Long: `preview resolves a runbook with the given parameters (missing ints take their minimum, enums
their first allowed value), applies the runbook policy and the guardrails, and prints every
command of every step in order. Nothing is executed and no cloud is contacted: values that only
exist at run time (current task definition revision, cluster, function name) are shown as
<placeholders>. With --app the app's deploy.yaml is used for the policy check (cloud,
environment, service runtime) and its region.`,
		RunE: func(cmd *cobra.Command, args []string) error {
			c, err := o.load()
			if err != nil {
				return err
			}
			cat, g, err := loadGuarded(c)
			if err != nil {
				return err
			}
			vals := map[string]string{}
			for _, kv := range params {
				k, v, ok := strings.Cut(kv, "=")
				if !ok {
					return fmt.Errorf("--param %q: use name=value", kv)
				}
				vals[k] = v
			}
			return previewRunbook(cmd.OutOrStdout(), c, cat, g, args[0], app, service, vals, asJSON)
		},
	}
	cmd.Flags().StringVar(&service, "service", "", "service the runbook acts on (default <service>)")
	cmd.Flags().StringArrayVar(&params, "param", nil, "parameter value, name=value (repeatable)")
	cmd.Flags().StringVar(&app, "app", "", "check the preview against this app's deploy.yaml (no cloud access)")
	cmd.Flags().BoolVar(&asJSON, "json", false, "print the dry run as JSON")
	return cmd
}

func previewRunbook(w io.Writer, c *config.Config, cat *runbook.Catalogue, g *guardrails.Guardrails, id, app, service string, vals map[string]string, asJSON bool) error {
	rb := cat.Get(id)
	if rb == nil {
		return fmt.Errorf("runbook %q is not in the catalogue", id)
	}
	ex := &runbook.Exec{}
	var res *runbook.Resolved
	var err error
	if app != "" {
		s, serr := spec.Load(filepath.Join(c.Root, "deployments", app, "deploy.yaml"))
		if serr != nil {
			return fmt.Errorf("no deploy spec for %s: %w", app, serr)
		}
		p := map[string]string{runbook.ServiceParam: service}
		for k, v := range vals {
			p[k] = v
		}
		for _, prm := range rb.Params { // fill unset values as the sample does
			if _, ok := p[prm.Name]; !ok && prm.Type == runbook.TypeInt {
				p[prm.Name] = fmt.Sprint(*prm.Min)
			} else if !ok && prm.Type == runbook.TypeEnum {
				p[prm.Name] = prm.Allowed[0]
			}
		}
		res, err = cat.Check(triage.AppOf(s), runbook.Proposal{RunbookID: id, Params: p})
		if err == nil {
			err = g.CheckResolved(app, res)
		}
		ex.App = app
		if s.Target.Cloud == "aws" {
			ex.Region = c.Targets.AWS.Region
		}
	} else {
		res, err = rb.SampleResolved(service, vals)
	}
	if err != nil {
		return err
	}
	steps, err := runbook.Preview(ex, res)
	if err != nil {
		return err
	}
	if asJSON {
		enc := json.NewEncoder(w)
		enc.SetIndent("", "  ")
		return enc.Encode(map[string]any{"runbook": rb.ID, "risk": rb.Risk, "params": res.ParamsText(), "rollback": rb.Rollback, "dry_run": true, "steps": steps})
	}
	fmt.Fprint(w, runbook.FormatPreview(res, steps))
	if rb.Rollback != nil {
		undo := "none — " + rb.Rollback.Reason
		if rb.Rollback.Runbook != "" {
			undo = rb.Rollback.Runbook + " — " + rb.Rollback.Reason
		}
		fmt.Fprintf(w, "\n  Rollback  %s\n  Approval  tier %s (templates/approval-policy.yaml)\n", undo, g.TierFor(rb.Risk))
	}
	return nil
}

func runbooksCmd(o *opts) *cobra.Command {
	return &cobra.Command{
		Use:   "runbooks",
		Args:  cobra.NoArgs,
		Short: "List the approved runbook catalogue (runbooks/*.yaml): id, runtimes, risk, parameters",
		RunE: func(cmd *cobra.Command, _ []string) error {
			c, err := o.load()
			if err != nil {
				return err
			}
			cat, err := runbook.Load(c.RunbooksDir())
			if err != nil {
				return err
			}
			w := tabwriter.NewWriter(cmd.OutOrStdout(), 0, 0, 2, ' ', 0)
			fmt.Fprintln(w, "ID\tRUNTIMES\tRISK\tENVIRONMENTS\tPARAMS")
			for _, r := range cat.Runbooks {
				var ps []string
				for _, p := range r.Params {
					if p.Type != runbook.TypeService {
						ps = append(ps, fmt.Sprintf("%s (%s)", p.Name, p.Limits()))
					} else {
						ps = append(ps, p.Name)
					}
				}
				fmt.Fprintf(w, "%s\t%s\t%s\t%s\t%s\n", r.ID, strings.Join(r.Runtimes, ","), r.Risk, strings.Join(r.Environments, ","), strings.Join(ps, ", "))
			}
			if err := w.Flush(); err != nil {
				return err
			}
			auto := "off"
			if c.Runbooks.AutoApproveSafeInDev {
				auto = "on (risk: safe runbooks in dev run without asking)"
			}
			fmt.Fprintf(cmd.OutOrStdout(), "\n%d runbook(s) in %s · auto-approval of safe runbooks in dev: %s\n", len(cat.Runbooks), c.RunbooksDir(), auto)
			return nil
		},
	}
}
