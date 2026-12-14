// Command infra-pilot turns an application repository into reviewed,
// policy-checked Terraform and deploys it after explicit human approval.
package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"regexp"
	"strings"
	"syscall"

	"github.com/spf13/cobra"

	"infra-pilot/internal/config"
	"infra-pilot/internal/execx"
	"infra-pilot/internal/pipeline"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
	"infra-pilot/internal/target"
	"infra-pilot/internal/trace"
)

// version is set at build time with -ldflags "-X main.version=...".
var version = "dev"

func main() {
	pipeline.ToolVersion = version
	ctx, stopper := execx.NewStopper(context.Background())
	ctx, tr := trace.With(ctx)
	sigs := make(chan os.Signal, 4)
	signal.Notify(sigs, os.Interrupt, syscall.SIGTERM)
	go handleSignals(sigs, stopper, os.Stderr, func() { os.Exit(130) })
	err := rootCmd().ExecuteContext(ctx)
	tr.Close() // run.end (os.Exit skips defers)
	if err != nil {
		if errors.As(err, new(shownError)) { // the result box already said what failed
			os.Exit(1)
		}
		msg := err.Error()
		if i := strings.IndexByte(msg, '\n'); i > 0 {
			msg = msg[:i]
		}
		fmt.Fprintf(os.Stderr, "\n  ✗ %s\n", msg)
		if lastLog != "" {
			fmt.Fprintf(os.Stderr, "  Details: %s\n", (&url.URL{Scheme: "file", Path: lastLog}).String())
		}
		os.Exit(1)
	}
}

// handleSignals turns Ctrl+C into stop requests: during terraform apply the first one stops
// Terraform safely (it finishes in-flight changes and saves the state; the pipeline says so),
// the next one kills it. Outside apply Ctrl+C stops the run at once, as before. SIGTERM always
// stops at once. A further Ctrl+C after the run was cancelled exits immediately.
func handleSignals(sigs <-chan os.Signal, st *execx.Stopper, w io.Writer, exit func()) {
	cancelled := false
	for sig := range sigs {
		if sig == syscall.SIGTERM {
			st.Force()
			cancelled = true
			continue
		}
		if cancelled {
			fmt.Fprintln(w, "\n  exiting now")
			exit()
			continue
		}
		switch st.Request() {
		case execx.StopGraceful: // the pipeline prints "stopping safely …"
		case execx.StopForced:
			cancelled = true
			fmt.Fprintln(w, "\n  ✗ forced stop: killing Terraform. The state lock may stay held; the next plan or destroy releases it if it is this machine's own stale lock.")
		default:
			cancelled = true
		}
	}
}

// screenHelp describes the output of deploy, apply and destroy.
const screenHelp = `On an interactive terminal this opens the full-screen UI for the run: live progress, the
approval screen (press a, type yes, Enter; nothing else approves) and the result, then exits
with the run's exit code. Use --plain (or INFRA_PILOT_PLAIN=1) for line output: one line per
phase (Prepare, Validate, Safety, Deploy, Verify) with a live spinner on a terminal, the
approval card with "[yes / no] ›", and a result box. Pipes, CI and delegated approval
(INFRA_PILOT_DELEGATED_APPROVAL) always use line output; --verbose shows every stage and the
full tool output.

Stopping during terraform apply is safe: the first Ctrl+C (q twice in the UI) lets Terraform
finish in-flight changes and save the state; a second Ctrl+C (Q in the UI) kills it. You are
then asked "Keep them, or destroy them? [keep / destroy]" (runs without a human keep them).`

// shownError is a failure the result box has already shown: main exits 1 without repeating it.
type shownError struct{ error }

func (e shownError) Unwrap() error { return e.error }

type opts struct {
	argErr                                  error // set by useArg when a path argument does not exist
	noWait, once                            bool
	verbose                                 bool
	plain                                   bool // line output instead of the full-screen UI
	open                                    bool
	app, repo, env, target, run, configPath string
	redraft, regenerate                     bool
	maxRemediations                         int
	// events and approve connect the pipeline to `infra-pilot ui` (nil for the CLI).
	events     func(pipeline.Event)
	approve    pipeline.ApproveFunc
	decideStop pipeline.DecideStopFunc
	// afterStop is set for the destroy chosen after stopping an apply (see destroyAfterStop).
	afterStop *pipeline.StoppedError
}

func rootCmd() *cobra.Command {
	o := &opts{}
	root := &cobra.Command{
		Use:   "infra-pilot",
		Short: "AI-assisted, context-aware infrastructure delivery with human approval",
		Long: `infra-pilot reads an application repository, drafts a deployment spec and Terraform with AI,
runs linting, security, policy and secret controls, has the AI review the plan, and applies
only the exact plan a human approved in the terminal.

On an interactive terminal, deploy, apply and destroy open the full-screen UI for that run
(live progress, approval screen where you type yes, result). --plain or INFRA_PILOT_PLAIN=1
keeps line output; pipes, CI and delegated runs (INFRA_PILOT_DELEGATED_APPROVAL) always use it.
Colour is used only on a real terminal (never with NO_COLOR or TERM=dumb).`,
		SilenceUsage:  true,
		SilenceErrors: true, // main prints one concise line plus the log link
	}
	root.PersistentFlags().BoolVarP(&o.verbose, "verbose", "v", false, "show full detail in the terminal (default: concise; detail goes to the run log)")
	root.PersistentFlags().BoolVar(&o.plain, "plain", false, "line output instead of the full-screen UI for deploy, apply and destroy (also INFRA_PILOT_PLAIN=1)")
	root.PersistentFlags().StringVar(&o.configPath, "config", "", "path to infra-pilot.yaml (default: search upwards from the current directory)")
	root.AddCommand(scanCmd(), versionCmd(), specCmd(o), generateCmd(o), planCmd(o), applyCmd(o), deployCmd(o), destroyCmd(o), statusCmd(o), diagnoseCmd(o))
	root.AddCommand(showCmd(o))
	root.AddCommand(lessonsCmd(o))
	root.AddCommand(sourcesCmd(o))
	root.AddCommand(chooseCmd(o))
	root.AddCommand(openCmd(o))
	root.AddCommand(applyPRCmd(o), watchCmd(o), prStatusCmd(o))
	root.AddCommand(uiCmd(o))
	root.AddCommand(triageCmd(o), withRunbookSubcommands(runbooksCmd(o), o), faultCmd(o))
	root.AddCommand(traceCmd(o))
	root.AddCommand(evalCmd(o))
	return root
}

func appFlags(c *cobra.Command, o *opts, withRepo bool) {
	c.Flags().StringVar(&o.app, "app", "", "application name (lowercase, hyphens); defaults to the repository folder name")
	if withRepo {
		c.Flags().StringVar(&o.repo, "repo", "", "path to the application repository")
		c.Flags().StringVar(&o.env, "env", "dev", "environment: dev or staging (profile, accepted risks; non-dev deploys to deployments/<app>-<env>)")
		c.Flags().StringVar(&o.target, "target", "auto", "auto (the AI chooses by fit and cost) or cloud:runtime ("+strings.Join(target.Supported, ", ")+")")
	} else {
		c.Flags().StringVar(&o.env, "env", "", "environment of the deployment (e.g. staging selects deployments/<app>-staging; default: the app as named)")
	}
}

func (o *opts) load() (*config.Config, error) {
	path := o.configPath
	if path == "" {
		var err error
		if path, err = config.Find("."); err != nil {
			return nil, err
		}
	}
	return config.Load(path)
}

// useArg lets commands take one positional argument: a repository path or an app name.
func (o *opts) useArg(args []string) {
	if len(args) == 0 {
		return
	}
	if st, err := os.Stat(args[0]); err == nil && st.IsDir() {
		if o.repo == "" {
			o.repo = args[0]
		}
		return
	}
	// Something that looks like a path but does not exist is a mistake, not an app name
	// (it once produced "first deployment of ../test-repos/x" with a nonsensical hint).
	if strings.ContainsRune(args[0], filepath.Separator) || strings.HasPrefix(args[0], ".") {
		abs, _ := filepath.Abs(args[0])
		wd, _ := os.Getwd()
		o.argErr = fmt.Errorf("repository not found: %s (paths are relative to the current folder %s)", abs, wd)
		return
	}
	if o.app == "" {
		o.app = args[0]
	}
}

// appNamePattern is the deploy spec's DNS-name rule for the app (internal/spec/spec.go dnsName).
// The name becomes a directory under deployments/ and .infra-pilot/runs/, so a name such as
// "../../x" must never reach filepath.Join.
var appNamePattern = regexp.MustCompile(`^[a-z][a-z0-9-]{0,38}[a-z0-9]$`)

// validAppName checks an app name given on the command line (--app or the positional argument).
func validAppName(name string) error {
	if !appNamePattern.MatchString(name) {
		return fmt.Errorf("invalid app name %q: use 2-40 lowercase letters, digits and hyphens, starting with a letter and not ending with a hyphen", name)
	}
	return nil
}

func (o *opts) resolveApp() error {
	if o.app != "" {
		if err := validAppName(o.app); err != nil {
			return err
		}
	}
	if o.app == "" && o.repo != "" {
		abs, _ := filepath.Abs(o.repo)
		o.app = appNameFromDir(filepath.Base(abs))
	}
	if o.app == "" {
		return errors.New("tell me which app: infra-pilot <command> <repo path or app name>")
	}
	return nil
}

// resolveEnv turns the app name into the deployment name of the environment: dev keeps the app
// name; any other environment uses <app>-<env> (deployments/<app>-<env>/, its own state key and
// resource names). Without --env, an existing deployment keeps the environment in its deploy.yaml.
func (o *opts) resolveEnv(c *config.Config) error {
	if o.env == "" || o.env == config.DefaultEnvironment {
		s, err := spec.Load(filepath.Join(c.Root, "deployments", o.app, "deploy.yaml"))
		if err == nil && s.Environment != "" {
			o.env = s.Environment
		}
		if o.env == "" { // a new deployment without --env is dev (an empty environment fails spec validation)
			o.env = config.DefaultEnvironment
		}
		return nil
	}
	if err := c.CheckEnvironment(o.env); err != nil {
		return err
	}
	o.app = config.DeploymentName(o.app, o.env)
	return nil
}

func (o *opts) targetSpec(c *config.Config) (spec.Target, error) {
	cloud, runtime, ok := strings.Cut(o.target, ":")
	if !ok {
		return spec.Target{}, fmt.Errorf("--target must be cloud:runtime, e.g. aws:serverless-container")
	}
	region := c.Targets.AWS.Region
	if cloud == "gcp" {
		region = c.Targets.GCP.Region
	}
	if err := target.Validate(cloud, runtime); err != nil {
		return spec.Target{}, err
	}
	return spec.Target{Cloud: cloud, Runtime: runtime, Region: region}, nil
}

func (o *opts) pipeline(cmd *cobra.Command) (*pipeline.P, *config.Config, error) {
	if o.argErr != nil {
		return nil, nil, o.argErr
	}
	c, err := o.load()
	if err != nil {
		return nil, nil, err
	}
	if err := o.resolveApp(); err != nil {
		return nil, nil, err
	}
	if err := o.resolveEnv(c); err != nil {
		return nil, nil, err
	}
	p := pipeline.New(c, o.app, cmd.OutOrStdout())
	p.Events, p.ApproveFunc, p.DecideStop, p.AfterStop = o.events, o.approve, o.decideStop, o.afterStop
	if ctx := cmd.Context(); ctx != nil {
		p.Trace = trace.From(ctx)
	}
	p.Display = display(cmd.OutOrStdout(), o.verbose)
	if !o.verbose {
		// Concise terminal; full detail in the run log.
		dir := filepath.Join(c.Root, ".infra-pilot", "runs", o.app)
		if err := os.MkdirAll(dir, 0o700); err == nil { // run logs hold ARNs and environment values: owner-only
			flag := os.O_CREATE | os.O_WRONLY | os.O_TRUNC
			if o.afterStop != nil { // the destroy continues the stopped run's log
				flag = os.O_CREATE | os.O_WRONLY | os.O_APPEND
			}
			if f, err := os.OpenFile(filepath.Join(dir, "last.log"), flag, 0o600); err == nil { // #nosec G304 -- fixed name in the app's runs directory
				_ = f.Chmod(0o600) // a last.log from an older version may still be 0644
				p.Out, lastLog = f, f.Name()
			}
		}
	}
	return p, c, nil
}

// lastLog is the detailed log of the current command, shown when something fails.
var lastLog string

func (o *opts) loadSpec(p *pipeline.P) (*spec.Spec, error) {
	s, err := spec.Load(p.SpecPath())
	if err != nil {
		return nil, fmt.Errorf("no deploy spec for %s (run `infra-pilot spec` or `deploy` first): %w", p.App, err)
	}
	return s, s.Validate()
}

func versionCmd() *cobra.Command {
	return &cobra.Command{Use: "version", Short: "Print the version",
		Run: func(cmd *cobra.Command, _ []string) { fmt.Fprintln(cmd.OutOrStdout(), version) }}
}

func scanCmd() *cobra.Command {
	var repo, out string
	cmd := &cobra.Command{
		Use:   "scan",
		Short: "Analyse a repository and write its application profile (no AI, no secret values)",
		RunE: func(cmd *cobra.Command, _ []string) error {
			p, err := scan.Scan(repo)
			if err != nil {
				return err
			}
			b, _ := json.MarshalIndent(p, "", "  ")
			b = append(b, '\n')
			if out == "" || out == "-" {
				_, err = cmd.OutOrStdout().Write(b)
				return err
			}
			if err := os.MkdirAll(filepath.Dir(out), 0o755); err != nil {
				return err
			}
			if err := os.WriteFile(out, b, 0o644); err != nil {
				return err
			}
			fmt.Fprintf(cmd.ErrOrStderr(), "profile written: %s (%d services, %d datastores, %d functions)\n", out, len(p.Services), len(p.Datastores), len(p.Functions))
			return nil
		},
	}
	cmd.Flags().StringVar(&repo, "repo", ".", "path to the application repository")
	cmd.Flags().StringVarP(&out, "out", "o", "", "output file (default: stdout)")
	return cmd
}

func specCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "spec",
		Short: "Scan the repository and have the AI draft deployments/<app>/deploy.yaml for review",
		RunE: func(cmd *cobra.Command, _ []string) error {
			p, c, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			t, err := o.targetSpec(c)
			if err != nil {
				return err
			}
			_, err = p.Spec(cmd.Context(), o.repo, o.env, t, true)
			return err
		},
	}
	appFlags(cmd, o, true)
	_ = cmd.MarkFlagRequired("repo")
	return cmd
}

func generateCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "generate",
		Short: "Have the AI write Terraform from deploy.yaml (guarded, validated, repaired)",
		RunE: func(cmd *cobra.Command, _ []string) error {
			p, _, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			s, err := o.loadSpec(p)
			if err != nil {
				return err
			}
			return p.Generate(cmd.Context(), s, true)
		},
	}
	appFlags(cmd, o, false)
	return cmd
}

// chooseCmd shows which cloud and runtime the AI would pick for a repository, without deploying.
func chooseCmd(o *opts) *cobra.Command {
	cmd := &cobra.Command{
		Use:   "choose [repo-path]",
		Short: "Show which cloud and runtime the AI would choose for a repository (by fit and cost), without deploying",
		Args:  cobra.MaximumNArgs(1),
		RunE: func(cmd *cobra.Command, args []string) error {
			o.useArg(args)
			p, c, err := o.pipeline(cmd)
			if err != nil {
				return err
			}
			o.target, o.redraft = "auto", true // always decide afresh
			_, err = o.resolveTarget(cmd, c, p)
			return err
		},
	}
	appFlags(cmd, o, false)
	return cmd
}

// appNameFromDir turns a repository folder name into a valid app name (lowercase letters, digits and
// hyphens): "bos-v1.5" -> "bos-v1-5", "My_App" -> "my-app".
func appNameFromDir(dir string) string {
	var b strings.Builder
	for _, r := range strings.ToLower(dir) {
		switch {
		case r >= 'a' && r <= 'z', r >= '0' && r <= '9':
			b.WriteRune(r)
		default:
			if s := b.String(); s != "" && !strings.HasSuffix(s, "-") {
				b.WriteByte('-')
			}
		}
	}
	return strings.Trim(b.String(), "-")
}
