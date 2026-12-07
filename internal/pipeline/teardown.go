package pipeline

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"regexp"
	"strings"
	"time"

	"infra-pilot/internal/execx"
	"infra-pilot/internal/tf"
)

// Destroy hardening, learned on real AWS (2026-12-03): the AI enables deletion protection to pass
// the scanners, so destroy failed; AWS then reported dependencies "in use" for a few minutes after
// their owners were deleted; and the registries created by the build step were left behind.

// transientDestroy matches AWS errors that clear once a just-deleted dependency is gone.
var transientDestroy = regexp.MustCompile(`(?i)InUse|DependencyViolation|has dependent object|currently in use|is being deleted|Request cancelled|deletion protection is enabled|Plugin did not respond|plugin crashed`)

// aws runs the AWS CLI with the deployment's environment and decodes JSON output into v (if non-nil).
func (p *P) awsCLI(ctx context.Context, v any, args ...string) error {
	res, err := execx.Run(ctx, execx.Cmd{Name: "aws", Args: append(args, "--region", p.Cfg.Targets.AWS.Region, "--output", "json"),
		Env: p.awsEnv(), Timeout: 2 * time.Minute})
	if err != nil || v == nil {
		return err
	}
	return json.Unmarshal([]byte(res.Stdout), v)
}

func (p *P) realAWS() bool { return !p.Cfg.Targets.AWS.Emulator }

// disableDeletionProtection turns deletion protection off on the app's load balancers, RDS instances
// and EC2 instances (termination protection; found by the app tag that every module sets) after the
// destroy was approved.
func (p *P) disableDeletionProtection(ctx context.Context) {
	p.disableTerminationProtection(ctx)
	var lbs struct {
		LoadBalancers []struct{ LoadBalancerArn string } `json:"LoadBalancers"`
	}
	if p.awsCLI(ctx, &lbs, "elbv2", "describe-load-balancers") == nil {
		for _, lb := range lbs.LoadBalancers {
			var tags struct {
				TagDescriptions []struct{ Tags []struct{ Key, Value string } } `json:"TagDescriptions"`
			}
			if p.awsCLI(ctx, &tags, "elbv2", "describe-tags", "--resource-arns", lb.LoadBalancerArn) != nil || !hasAppTag(tags.TagDescriptions, p.App) {
				continue
			}
			if p.awsCLI(ctx, nil, "elbv2", "modify-load-balancer-attributes", "--load-balancer-arn", lb.LoadBalancerArn,
				"--attributes", "Key=deletion_protection.enabled,Value=false") == nil {
				p.step("deletion protection turned off: %s", lb.LoadBalancerArn[strings.LastIndex(lb.LoadBalancerArn, ":")+1:])
			}
		}
	}
	var dbs struct {
		DBInstances []struct {
			DBInstanceIdentifier string
			DeletionProtection   bool
			TagList              []struct{ Key, Value string }
		} `json:"DBInstances"`
	}
	if p.awsCLI(ctx, &dbs, "rds", "describe-db-instances") == nil {
		for _, db := range dbs.DBInstances {
			if !db.DeletionProtection || !tagged(db.TagList, p.App) {
				continue
			}
			if p.awsCLI(ctx, nil, "rds", "modify-db-instance", "--db-instance-identifier", db.DBInstanceIdentifier,
				"--no-deletion-protection", "--apply-immediately") == nil {
				p.step("deletion protection turned off: rds %s", db.DBInstanceIdentifier)
			}
		}
	}
}

func hasAppTag(d []struct{ Tags []struct{ Key, Value string } }, app string) bool {
	return len(d) > 0 && tagged(d[0].Tags, app)
}

func tagged(tags []struct{ Key, Value string }, app string) bool {
	for _, t := range tags {
		if t.Key == "app" && t.Value == app {
			return true
		}
	}
	return false
}

// retryDestroy re-plans and applies the remaining deletions after a transient AWS error. The
// approval covered destroying this deployment; a retry plan may only delete, never create or change.
func (p *P) retryDestroy(ctx context.Context, dir string, log io.Writer, firstErr error) error {
	err := firstErr
	for attempt := 1; attempt <= 3 && err != nil && transientDestroy.MatchString(err.Error()+p.tail(dir)); attempt++ {
		p.say("  • destroy hit a transient AWS dependency error; retrying the remaining deletions (%d/3)", attempt)
		time.Sleep(time.Duration(attempt) * 30 * time.Second)
		bin := filepath.Join(dir, fmt.Sprintf("destroy-retry-%d.bin", attempt))
		t := p.tf(log)
		t.Parallelism = p.parallelism(10) // the AWS provider has stopped responding under the default load during destroys
		if err = t.Plan(ctx, bin, true, p.destroyVarFiles(dir)...); err != nil {
			return err
		}
		pj, serr := t.ShowJSON(ctx, bin)
		if serr != nil {
			return serr
		}
		sum, serr := tf.Summarise(pj)
		if serr != nil {
			return serr
		}
		if sum.Create+sum.Update+sum.Replace > 0 {
			return fmt.Errorf("destroy retry refused: the new plan does more than delete (%d create, %d update, %d replace)", sum.Create, sum.Update, sum.Replace)
		}
		if sum.Delete == 0 {
			return nil
		}
		err = t.Apply(ctx, bin)
	}
	return err
}

// destroyVarFiles returns the image var file for a re-plan: the run's own, else (a destroy run
// builds no images) the one from the latest run that built them, as the first destroy plan does.
func (p *P) destroyVarFiles(dir string) []string {
	if vf := filepath.Join(dir, "images.tfvars.json"); fileExists(vf) {
		return []string{vf}
	}
	if prev := p.previousImages(filepath.Base(dir)); prev != "" {
		return []string{prev}
	}
	return nil
}

// tail returns the end of the run's terraform log (error details are written there, not in err).
func (p *P) tail(dir string) string {
	b, _ := os.ReadFile(filepath.Join(dir, "terraform.log")) // #nosec G304 -- log of a run directory
	if len(b) > 64<<10 {
		b = b[len(b)-64<<10:]
	}
	return string(b)
}

// deleteRegistries removes the ECR repositories the build step created for the app (outside Terraform).
func (p *P) deleteRegistries(ctx context.Context) {
	var repos struct {
		Repositories []struct{ RepositoryName string } `json:"repositories"`
	}
	if p.awsCLI(ctx, &repos, "ecr", "describe-repositories") != nil {
		return
	}
	for _, r := range repos.Repositories {
		if strings.HasPrefix(r.RepositoryName, p.App+"/") && p.awsCLI(ctx, nil, "ecr", "delete-repository", "--repository-name", r.RepositoryName, "--force") == nil {
			p.step("deleted image registry %s", r.RepositoryName)
		}
	}
}

// transientApply matches AWS API errors after which re-planning and applying again is safe
// (for example the provider retried a slow CreateService that had already succeeded).
var transientApply = regexp.MustCompile(`(?i)not idempotent|ThrottlingException|Rate exceeded|RequestLimitExceeded|InternalFailure|ServiceUnavailable|timeout while waiting|connection reset|Plugin did not respond|plugin crashed`)

// retryApply re-plans after a transient AWS error and applies the new plan only when every change
// in it was already part of the approved plan (same addresses and actions), so nothing unapproved runs.
func (p *P) retryApply(ctx context.Context, dir string, log io.Writer, firstErr error) error {
	approved, err := os.ReadFile(filepath.Join(dir, "plan.json")) // #nosec G304 -- approved plan of the run directory
	if err != nil {
		return firstErr
	}
	ok := map[string]string{}
	if sum, serr := tf.Summarise(approved); serr == nil {
		for _, c := range sum.Changes {
			ok[c.Address] = strings.Join(c.Actions, ",")
		}
	}
	err = firstErr
	for attempt := 1; attempt <= 2 && err != nil && transientApply.MatchString(err.Error()+p.tail(dir)); attempt++ {
		p.say("  • transient AWS error during apply; re-planning the remaining changes (%d/2)", attempt)
		time.Sleep(time.Duration(attempt) * 20 * time.Second)
		bin := filepath.Join(dir, fmt.Sprintf("apply-retry-%d.bin", attempt))
		t := p.tf(log)
		if err = t.Plan(ctx, bin, false, p.destroyVarFiles(dir)...); err != nil {
			return err
		}
		pj, serr := t.ShowJSON(ctx, bin)
		if serr != nil {
			return serr
		}
		sum, serr := tf.Summarise(pj)
		if serr != nil {
			return serr
		}
		for _, c := range sum.Changes {
			got := strings.Join(c.Actions, ",")
			// A resource the approved plan creates may come back as a replacement when its creation
			// failed half-way (Terraform marks it tainted, e.g. an SQS attribute wait timed out on a
			// network drop, 2026-12-05). Recreating it is still the approved create, nothing more.
			if ok[c.Address] == "create" && (got == "delete,create" || got == "create,delete") {
				continue
			}
			if ok[c.Address] != got {
				return fmt.Errorf("apply retry refused: %s (%s) was not in the approved plan", c.Address, strings.Join(c.Actions, ","))
			}
		}
		if len(sum.Changes) == 0 {
			return nil
		}
		err = t.Apply(ctx, bin)
	}
	return err
}

// disableTerminationProtection turns EC2 termination protection off on the app's instances (the
// ec2-compose-host module enables it in staging), so an approved destroy is not stopped by it.
func (p *P) disableTerminationProtection(ctx context.Context) {
	var res struct {
		Reservations []struct {
			Instances []struct {
				InstanceId string
				Tags       []struct{ Key, Value string }
			}
		}
	}
	if p.awsCLI(ctx, &res, "ec2", "describe-instances", "--filters",
		"Name=instance-state-name,Values=pending,running,stopping,stopped") != nil {
		return
	}
	for _, r := range res.Reservations {
		for _, in := range r.Instances {
			if !tagged(in.Tags, p.App) {
				continue
			}
			if p.awsCLI(ctx, nil, "ec2", "modify-instance-attribute", "--instance-id", in.InstanceId,
				"--no-disable-api-termination") == nil {
				p.step("termination protection turned off: %s", in.InstanceId)
			}
		}
	}
}
