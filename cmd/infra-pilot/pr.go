package main

import (
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"time"

	"github.com/spf13/cobra"

	"infra-pilot/internal/config"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/spec"
)

// prFinish raises (or reuses) the pull request for a prepared run and, unless --no-wait,
// waits for its approval on GitHub, then applies, comments and merges.
func prFinish(cmd *cobra.Command, o *opts, p *pipeline.P, s *spec.Spec, r *pipeline.Run) error {
	out := cmd.OutOrStdout()
	if r.Gates != nil && r.Gates.Blocked {
		return errors.New("plan is blocked by the checks; nothing was pushed")
	}
	if r.PR == nil || r.PR.State != "OPEN" {
		if err := p.RaisePR(cmd.Context(), s, r); err != nil {
			return err
		}
	}
	fmt.Fprintf(out, "\n  ✓ pull request %s\n", r.PR.URL)
	if o.noWait {
		fmt.Fprintf(out, "  Approve it on GitHub; then `infra-pilot watch` (or the GitHub Actions workflow) applies it.\n")
		return nil
	}
	fmt.Fprintf(out, "  … waiting for approval on GitHub (Ctrl+C stops waiting; the pull request stays open)\n")
	if err := p.WaitForPR(cmd.Context(), s, r); err != nil {
		return err
	}
	fmt.Fprintf(out, "\n  ✔ %s deployed and healthy; pull request merged\n", p.App)
	return nil
}

// loadPRRun finds the app and run behind an infra-pilot pull request branch.
func loadPRRun(cmd *cobra.Command, o *opts, branch string) (*pipeline.P, *spec.Spec, *pipeline.Run, error) {
	app, runID, ok := pipeline.ParsePRBranch(branch)
	if !ok {
		return nil, nil, nil, fmt.Errorf("branch %q was not raised by infra-pilot", branch)
	}
	o.app = app
	p, _, err := o.pipeline(cmd)
	if err != nil {
		return nil, nil, nil, err
	}
	r, err := p.LoadRun(runID)
	if err != nil {
		return nil, nil, nil, fmt.Errorf("run %s of %s is not available on this machine: %w", runID, app, err)
	}
	s, err := o.loadSpec(p)
	if err != nil {
		return nil, nil, nil, err
	}
	return p, s, r, nil
}

func requirePRMode(c *config.Config) error {
	if !c.PRMode() {
		return errors.New("approval.mode is terminal in infra-pilot.yaml; set it to pr (with approval.github.repo and approvers) to use pull requests")
	}
	return nil
}

func applyPRCmd(o *opts) *cobra.Command {
	return &cobra.Command{
		Use:   "apply-pr <pull-request-number>",
		Args:  cobra.ExactArgs(1),
		Short: "Apply an approved infra-pilot pull request (used by the GitHub Actions workflow)",
		RunE: func(cmd *cobra.Command, args []string) error {
			n, err := strconv.Atoi(args[0])
			if err != nil {
				return fmt.Errorf("pull request number expected, got %q", args[0])
			}
			c, err := o.load()
			if err != nil {
				return err
			}
			if err := requirePRMode(c); err != nil {
				return err
			}
			gh := pipeline.New(c, "", cmd.OutOrStdout()).GitHubClient()
			pr, err := gh.View(cmd.Context(), strconv.Itoa(n))
			if err != nil {
				return err
			}
			p, s, r, err := loadPRRun(cmd, o, pr.HeadBranch)
			if err != nil {
				return err
			}
			if r.PR == nil {
				r.PR = &pipeline.PRRecord{Repo: c.Approval.GitHub.Repo, Number: pr.Number, URL: pr.URL, Branch: pr.HeadBranch}
			}
			_, d, err := p.PRDecision(cmd.Context(), r)
			if err != nil {
				return err
			}
			if !d.Approved {
				return fmt.Errorf("pull request #%d is not approved: %s", n, d.Reason)
			}
			if err := p.ApplyFromPR(cmd.Context(), s, r, d); err != nil {
				return err
			}
			fmt.Fprintf(cmd.OutOrStdout(), "\n  ✔ %s deployed and healthy; pull request #%d merged\n", p.App, n)
			return nil
		},
	}
}

func watchCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "watch",
		Short: "Apply infra-pilot pull requests as soon as they are approved (long-running; Ctrl+C to stop)",
		RunE: func(cmd *cobra.Command, _ []string) error {
			c, err := o.load()
			if err != nil {
				return err
			}
			if err := requirePRMode(c); err != nil {
				return err
			}
			out := cmd.OutOrStdout()
			gh := pipeline.New(c, "", out).GitHubClient()
			fmt.Fprintf(out, "  watching %s for approved infra-pilot pull requests (every %s)\n", c.Approval.GitHub.Repo, c.Approval.PollInterval)
			for {
				prs, err := gh.ListOpen(cmd.Context(), pipeline.PRLabel)
				if err != nil {
					fmt.Fprintf(out, "  ✗ cannot list pull requests: %v\n", err)
				}
				for _, pr := range prs {
					p, s, r, err := loadPRRun(cmd, o, pr.HeadBranch)
					if err != nil {
						continue // raised elsewhere or for an app this machine does not hold
					}
					if r.PR == nil {
						r.PR = &pipeline.PRRecord{Repo: c.Approval.GitHub.Repo, Number: pr.Number, URL: pr.URL, Branch: pr.HeadBranch}
					}
					if _, d, err := p.PRDecision(cmd.Context(), r); err == nil && d.Approved {
						fmt.Fprintf(out, "  → #%d %s approved: applying\n", pr.Number, p.App)
						if err := p.ApplyFromPR(cmd.Context(), s, r, d); err != nil {
							fmt.Fprintf(out, "  ✗ #%d %s: %v\n", pr.Number, p.App, err)
						} else {
							fmt.Fprintf(out, "  ✔ #%d %s deployed and healthy; merged\n", pr.Number, p.App)
						}
					}
				}
				if o.once {
					return nil
				}
				select {
				case <-cmd.Context().Done():
					return nil
				case <-time.After(c.Approval.PollInterval):
				}
			}
		},
	}
	cmd.Flags().BoolVar(&o.once, "once", false, "check once and exit (for cron or CI)")
	return cmd
}

func prStatusCmd(o *opts) *cobra.Command {
	return &cobra.Command{
		Use:   "pr <app-name>",
		Args:  cobra.ExactArgs(1),
		Short: "Show the pull request and approval status of an app's latest raised plan",
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, c, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			if err := requirePRMode(c); err != nil {
				return err
			}
			r, err := latestPRRun(p)
			if err != nil {
				return err
			}
			pr, d, err := p.PRDecision(cmd.Context(), r)
			if err != nil {
				return err
			}
			out := cmd.OutOrStdout()
			fmt.Fprintf(out, "  %s  run %s\n  Pull request  %s (%s)\n  Approval      %s\n", p.App, r.ID, pr.URL, pr.State, d.Reason)
			return nil
		},
	}
}

// latestPRRun returns the newest run of the app that raised a pull request.
func latestPRRun(p *pipeline.P) (*pipeline.Run, error) {
	entries, err := os.ReadDir(p.RunsDir())
	if err != nil {
		return nil, fmt.Errorf("no runs for %s", p.App)
	}
	var ids []string
	for _, e := range entries {
		if e.IsDir() {
			if _, err := os.Stat(filepath.Join(p.RunsDir(), e.Name(), "run.json")); err == nil {
				ids = append(ids, e.Name())
			}
		}
	}
	sort.Sort(sort.Reverse(sort.StringSlice(ids)))
	for _, id := range ids {
		if r, err := p.LoadRun(id); err == nil && r.PR != nil {
			return r, nil
		}
	}
	return nil, fmt.Errorf("%s has no pull request yet; run `infra-pilot deploy %s`", p.App, p.App)
}
