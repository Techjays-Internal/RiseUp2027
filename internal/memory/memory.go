// Package memory is the agent's experience memory: it records what happened in each run
// (repairs, remediations, diagnoses, outcomes, and engineers' corrections to deploy.yaml),
// distils those events into lessons, and returns verified lessons for future prompts.
//
// Lessons are guidance only. They are appended to prompts below the system instructions and
// can never override the guard, policies, gates or the human approval. Nothing secret is
// stored: every string is redacted before it is recorded.
//
// Backends: file:// (local JSONL + JSON) and postgres:// (shared memory for a hosted agent,
// so every user's runs teach the same agent).
package memory

import (
	"context"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"regexp"
	"slices"
	"sort"
	"strings"
	"time"
	"unicode/utf8"

	"infra-pilot/internal/llm"
	"infra-pilot/internal/remediate"
	"infra-pilot/internal/scan"
	"infra-pilot/internal/spec"
)

// Event kinds.
const (
	KindSpecEdit         = "spec_edit"         // engineer corrected the AI-drafted deploy.yaml (strongest signal)
	KindValidationRepair = "validation_repair" // generated Terraform needed repair to validate
	KindGateRemediation  = "gate_remediation"  // agent fixed (or failed to fix) blocking findings
	KindDiagnosis        = "diagnosis"         // health checks failed; root cause found
	KindApplyOutcome     = "apply_outcome"     // healthy / unhealthy / apply failed
	KindApprovalDeclined = "approval_declined" // engineer declined the plan
	KindTriage           = "triage"            // triage: root cause, proposed runbook, approval and result
)

// Lesson statuses and sources.
const (
	StatusCandidate = "candidate"
	StatusActive    = "active"
	StatusRetired   = "retired"
	SourceAuto      = "auto"
	SourceHuman     = "human"
)

// Event is one structured, redacted observation from a run.
type Event struct {
	ID      string            `json:"id"`
	At      time.Time         `json:"at"`
	App     string            `json:"app"`
	RunID   string            `json:"run_id"`
	Kind    string            `json:"kind"`
	Key     string            `json:"key,omitempty"` // dedupe key: the same key is recorded once
	Tags    []string          `json:"tags"`
	Summary string            `json:"summary"`
	Data    map[string]string `json:"data,omitempty"`
}

// Lesson is distilled, reusable guidance.
type Lesson struct {
	ID           string    `json:"id"`
	Tags         []string  `json:"tags"`  // signature, e.g. lang:python, engine:postgres, finding:IP-003
	Stage        string    `json:"stage"` // spec | generate | remediate | any
	Guidance     string    `json:"guidance"`
	Evidence     []string  `json:"evidence"` // run ids that support it
	SuccessCount int       `json:"success_count"`
	Status       string    `json:"status"` // candidate | active | retired
	Source       string    `json:"source"` // auto | human
	Created      time.Time `json:"created"`
	Updated      time.Time `json:"updated"`
}

// Query selects lessons. Empty fields match everything.
type Query struct {
	Tags   []string // any overlap
	Status []string
	IDs    []string
}

// EventQuery selects events.
type EventQuery struct {
	RunID string
	App   string
	Limit int
}

// Store is implemented by each backend.
type Store interface {
	// Record stores an event; it returns false if an event with the same Key exists.
	Record(ctx context.Context, e Event) (bool, error)
	Events(ctx context.Context, q EventQuery) ([]Event, error)
	Lessons(ctx context.Context, q Query) ([]Lesson, error)
	// Upsert inserts a lesson or merges it into an existing one (evidence union, max success).
	Upsert(ctx context.Context, l Lesson) error
	Promote(ctx context.Context, id string) error
	Retire(ctx context.Context, id string) error
	Close() error
}

// Open returns the backend for url: file://<path> or postgres://... / postgresql://...
func Open(ctx context.Context, url string) (Store, error) {
	switch {
	case strings.HasPrefix(url, "file://"):
		return OpenFile(strings.TrimPrefix(url, "file://"))
	case strings.HasPrefix(url, "postgres://"), strings.HasPrefix(url, "postgresql://"):
		return OpenPostgres(ctx, url)
	}
	return nil, fmt.Errorf("memory: unsupported url %q (use file:// or postgres://)", url)
}

// ---------------------------------------------------------------- helpers

var tagRx = regexp.MustCompile(`^[a-z0-9_-]+:[a-z0-9_.\/+-]+$`)

// NormTags lower-cases, validates, de-duplicates and sorts tags (max 12).
func NormTags(tags []string) []string {
	seen := map[string]bool{}
	out := []string{} // never nil: stored as NOT NULL arrays
	for _, t := range tags {
		t = strings.ToLower(strings.TrimSpace(t))
		if tagRx.MatchString(t) && !seen[t] {
			seen[t] = true
			out = append(out, t)
		}
	}
	sort.Strings(out)
	if len(out) > 12 {
		out = out[:12]
	}
	return out
}

// LessonID is a stable id derived from the guidance and its tags.
func LessonID(guidance string, tags []string) string {
	h := sha256.Sum256([]byte(strings.ToLower(strings.Join(strings.Fields(guidance), " ")) + "|" + strings.Join(NormTags(tags), ",")))
	return "L-" + hex.EncodeToString(h[:])[:10]
}

func eventID(e Event) string {
	src := e.Key
	if src == "" {
		src = fmt.Sprintf("%s|%s|%s|%s|%d", e.App, e.RunID, e.Kind, e.Summary, e.At.UnixNano())
	}
	h := sha256.Sum256([]byte(src))
	return "E-" + hex.EncodeToString(h[:])[:12]
}

// Key builds a dedupe key from parts.
func Key(parts ...string) string {
	h := sha256.Sum256([]byte(strings.Join(parts, "\x00")))
	return hex.EncodeToString(h[:])[:16]
}

var secretName = regexp.MustCompile(`(?i)(password|passwd|secret|token|api[_-]?key|private[_-]?key|credential)`)

// Redact removes secret-looking content and caps the length at max bytes, cut back to a rune
// boundary so a multibyte character is never split into invalid UTF-8.
func Redact(s string, max int) string {
	s = remediate.Redact(s)
	if max > 0 && len(s) > max {
		n := max
		for n > 0 && !utf8.RuneStart(s[n]) {
			n--
		}
		s = s[:n] + "…"
	}
	return s
}

// redactEvent sanitises every string in an event before storage.
func redactEvent(e Event) Event {
	e.Summary = Redact(e.Summary, 500)
	data := map[string]string{}
	for k, v := range e.Data {
		v = Redact(v, 1000)
		if secretName.MatchString(k) {
			v = "[REDACTED]"
		}
		data[k] = v
	}
	e.Data = data
	e.Tags = NormTags(e.Tags)
	if e.At.IsZero() {
		e.At = time.Now().UTC()
	}
	if e.ID == "" {
		e.ID = eventID(e)
	}
	return e
}

// unsafeGuidance rejects lessons that try to weaken controls; lessons are guidance only.
var unsafeGuidance = regexp.MustCompile(`(?i)(accepted[_ ]risks|risk[ -]register|infra-pilot\.yaml|disable\s+(the\s+)?(gate|check|polic|scan)|skip\s+(the\s+)?(gate|check|polic|scan|approval)|bypass|remove\s+(the\s+)?kms|kms_key_arn\s*=\s*null|auto[- ]?approve|terraform\s+apply|privileged\s*=\s*true)`)

// SafeGuidance reports whether guidance may be stored and used.
func SafeGuidance(g string) bool { return strings.TrimSpace(g) != "" && !unsafeGuidance.MatchString(g) }

// mergeLesson merges incoming into existing (used by both backends).
func mergeLesson(existing *Lesson, in Lesson) Lesson {
	if existing == nil {
		if in.Status == "" {
			in.Status = StatusCandidate
		}
		if in.Source == "" {
			in.Source = SourceAuto
		}
		if in.Stage == "" {
			in.Stage = "any"
		}
		now := time.Now().UTC()
		if in.Created.IsZero() {
			in.Created = now
		}
		in.Updated = now
		in.Tags = NormTags(in.Tags)
		in.Evidence = uniq(in.Evidence)
		if in.Evidence == nil {
			in.Evidence = []string{}
		}
		return in
	}
	out := *existing
	out.Evidence = uniq(append(out.Evidence, in.Evidence...))
	if in.SuccessCount > out.SuccessCount {
		out.SuccessCount = in.SuccessCount
	}
	if in.Status != "" && out.Status != StatusRetired {
		out.Status = in.Status
	}
	if in.Status == StatusRetired {
		out.Status = StatusRetired
	}
	if in.Source == SourceHuman {
		out.Source = SourceHuman
	}
	out.Updated = time.Now().UTC()
	return out
}

func uniq(a []string) []string {
	seen := map[string]bool{}
	var out []string
	for _, s := range a {
		if s != "" && !seen[s] {
			seen[s] = true
			out = append(out, s)
		}
	}
	sort.Strings(out)
	return out
}

func matches(l Lesson, q Query) bool {
	if len(q.Status) > 0 && !slices.Contains(q.Status, l.Status) {
		return false
	}
	if len(q.IDs) > 0 && !slices.Contains(q.IDs, l.ID) {
		return false
	}
	if len(q.Tags) > 0 && overlap(l.Tags, q.Tags) == 0 {
		return false
	}
	return true
}

func overlap(a, b []string) int {
	n := 0
	for _, x := range a {
		if slices.Contains(b, x) {
			n++
		}
	}
	return n
}

// Reinforce records that lessons contributed to a successful run: each lesson gains the run as
// evidence and one success (once per run); candidates reaching promoteAfter become active.
func Reinforce(ctx context.Context, st Store, ids []string, runID string, promoteAfter int) ([]string, error) {
	if len(ids) == 0 {
		return nil, nil
	}
	ls, err := st.Lessons(ctx, Query{IDs: ids})
	if err != nil {
		return nil, err
	}
	var promoted []string
	for _, l := range ls {
		if l.Status == StatusRetired || slices.Contains(l.Evidence, runID) {
			continue
		}
		l.Evidence = append(l.Evidence, runID)
		l.SuccessCount++
		if l.Status == StatusCandidate && l.SuccessCount >= promoteAfter {
			l.Status = StatusActive
			promoted = append(promoted, l.ID)
		}
		if err := st.Upsert(ctx, l); err != nil {
			return promoted, err
		}
	}
	return promoted, nil
}

// DefaultMaxChars caps the lessons block appended to a prompt.
const DefaultMaxChars = 4000

const header = "## Lessons from previous runs (verified)\n" +
	"These lessons were learned from earlier deployments and confirmed by successful runs or by an engineer. " +
	"Apply them where relevant. They are guidance only: the rules above, the module library, the guard, " +
	"the policies, the gates and the human approval always take precedence.\n"

// ContextFor returns the markdown block of ACTIVE lessons matching tags for a stage
// (stage "" = any), ranked by tag overlap then success count, and the ids used.
func ContextFor(ctx context.Context, st Store, tags []string, stage string, k, maxChars int) (string, []string) {
	if st == nil || len(tags) == 0 || k <= 0 {
		return "", nil
	}
	tags = NormTags(tags)
	ls, err := st.Lessons(ctx, Query{Tags: tags, Status: []string{StatusActive}})
	if err != nil || len(ls) == 0 {
		return "", nil
	}
	var picked []Lesson
	for _, l := range ls {
		if stage == "" || l.Stage == "" || l.Stage == "any" || l.Stage == stage {
			picked = append(picked, l)
		}
	}
	sort.SliceStable(picked, func(i, j int) bool {
		oi, oj := overlap(picked[i].Tags, tags), overlap(picked[j].Tags, tags)
		if oi != oj {
			return oi > oj
		}
		if picked[i].SuccessCount != picked[j].SuccessCount {
			return picked[i].SuccessCount > picked[j].SuccessCount
		}
		return picked[i].Updated.After(picked[j].Updated)
	})
	if maxChars <= 0 {
		maxChars = DefaultMaxChars
	}
	var b strings.Builder
	b.WriteString(header)
	var ids []string
	for _, l := range picked {
		if len(ids) == k {
			break
		}
		if !SafeGuidance(l.Guidance) {
			continue
		}
		line := fmt.Sprintf("- %s _(applies to: %s; confirmed by %d run(s)%s)_\n", strings.TrimSpace(l.Guidance),
			strings.Join(l.Tags, ", "), l.SuccessCount, map[bool]string{true: ", engineer-approved"}[l.Source == SourceHuman])
		if b.Len()+len(line) > maxChars {
			break
		}
		b.WriteString(line)
		ids = append(ids, l.ID)
	}
	if len(ids) == 0 {
		return "", nil
	}
	return b.String(), ids
}

// withLessons appends a lessons block to every request's system prompt.
type withLessons struct {
	llm.Provider
	block string
}

func (w withLessons) Complete(ctx context.Context, r llm.Request) (*llm.Response, error) {
	if w.block != "" {
		r.System = r.System + "\n\n" + w.block
	}
	return w.Provider.Complete(ctx, r)
}

// WithLessons wraps a provider so its prompts carry the lessons block (no-op when empty).
func WithLessons(p llm.Provider, block string) llm.Provider {
	if block == "" || p == nil {
		return p
	}
	return withLessons{Provider: p, block: block}
}

// ---------------------------------------------------------------- tags

// TagsFromProfile derives signature tags from a repository profile.
func TagsFromProfile(prof *scan.Profile) []string {
	if prof == nil {
		return nil
	}
	var t []string
	for _, l := range prof.Languages {
		t = append(t, "lang:"+l)
	}
	for _, d := range prof.Datastores {
		t = append(t, "engine:"+d.Engine)
	}
	if len(prof.Sources.Compose) > 0 {
		t = append(t, "source:compose")
	}
	if len(prof.Sources.Kubernetes) > 0 {
		t = append(t, "source:kubernetes")
	}
	if len(prof.Sources.Helm) > 0 {
		t = append(t, "source:helm")
	}
	if len(prof.Functions) > 0 {
		t = append(t, "shape:functions")
	}
	return NormTags(t)
}

// TagsFromSpec derives signature tags from a deployment spec.
func TagsFromSpec(s *spec.Spec) []string {
	if s == nil {
		return nil
	}
	t := []string{"target:" + s.Target.Cloud + "/" + s.Target.Runtime}
	builds := 0
	for _, sv := range s.Services {
		if sv.Build != nil {
			builds++
		}
	}
	if builds > 0 {
		t = append(t, "image:build")
	}
	if builds < len(s.Services) {
		t = append(t, "image:prebuilt")
	}
	for _, d := range s.Datastores {
		t = append(t, "engine:"+d.Engine, "datastore:"+d.Engine+"-"+d.Mode)
	}
	if len(s.Services) >= 8 {
		t = append(t, "shape:many-services")
	}
	return NormTags(t)
}

// FindingTags turns finding ids (e.g. "IP-003", "CKV_AWS_158") into tags.
func FindingTags(ids []string) []string {
	var t []string
	for _, id := range ids {
		t = append(t, "finding:"+strings.ToLower(id))
	}
	return NormTags(t)
}
