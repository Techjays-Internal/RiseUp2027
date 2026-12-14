package memory

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"

	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
)

// pgStore is the shared memory for a hosted agent: every user's runs record events here
// and every run retrieves lessons from here.
type pgStore struct {
	pool *pgxpool.Pool
}

const schema = `
CREATE TABLE IF NOT EXISTS ip_events (
  id      text PRIMARY KEY,
  at      timestamptz NOT NULL,
  app     text NOT NULL DEFAULT '',
  run_id  text NOT NULL DEFAULT '',
  kind    text NOT NULL,
  key     text UNIQUE,
  tags    text[] NOT NULL DEFAULT '{}',
  summary text NOT NULL DEFAULT '',
  data    jsonb NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS ip_events_run  ON ip_events (run_id);
CREATE INDEX IF NOT EXISTS ip_events_tags ON ip_events USING gin (tags);
CREATE TABLE IF NOT EXISTS ip_lessons (
  id            text PRIMARY KEY,
  tags          text[] NOT NULL DEFAULT '{}',
  stage         text NOT NULL DEFAULT 'any',
  guidance      text NOT NULL,
  evidence      jsonb NOT NULL DEFAULT '[]',
  success_count int  NOT NULL DEFAULT 0,
  status        text NOT NULL,
  source        text NOT NULL,
  created       timestamptz NOT NULL,
  updated       timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS ip_lessons_tags ON ip_lessons USING gin (tags);
CREATE INDEX IF NOT EXISTS ip_lessons_status ON ip_lessons (status);
`

// OpenPostgres connects and applies the schema (idempotent).
func OpenPostgres(ctx context.Context, url string) (Store, error) {
	pool, err := pgxpool.New(ctx, url)
	if err != nil {
		return nil, fmt.Errorf("memory: postgres: %w", err)
	}
	if _, err := pool.Exec(ctx, schema); err != nil {
		pool.Close()
		return nil, fmt.Errorf("memory: postgres schema: %w", err)
	}
	return &pgStore{pool: pool}, nil
}

func (p *pgStore) Close() error { p.pool.Close(); return nil }

func (p *pgStore) Record(ctx context.Context, e Event) (bool, error) {
	e = redactEvent(e)
	data, _ := json.Marshal(e.Data)
	var key any
	if e.Key != "" {
		key = e.Key
	}
	tag, err := p.pool.Exec(ctx, `INSERT INTO ip_events (id, at, app, run_id, kind, key, tags, summary, data)
		VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9) ON CONFLICT DO NOTHING`,
		e.ID, e.At, e.App, e.RunID, e.Kind, key, e.Tags, e.Summary, data)
	if err != nil {
		return false, err
	}
	return tag.RowsAffected() > 0, nil
}

func (p *pgStore) Events(ctx context.Context, q EventQuery) ([]Event, error) {
	limit := q.Limit
	if limit <= 0 {
		limit = 1000
	}
	rows, err := p.pool.Query(ctx, `SELECT id, at, app, run_id, kind, coalesce(key,''), tags, summary, data FROM ip_events
		WHERE ($1 = '' OR run_id = $1) AND ($2 = '' OR app = $2) ORDER BY at DESC LIMIT $3`, q.RunID, q.App, limit)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []Event
	for rows.Next() {
		var e Event
		var data []byte
		if err := rows.Scan(&e.ID, &e.At, &e.App, &e.RunID, &e.Kind, &e.Key, &e.Tags, &e.Summary, &data); err != nil {
			return nil, err
		}
		_ = json.Unmarshal(data, &e.Data)
		out = append([]Event{e}, out...) // chronological
	}
	return out, rows.Err()
}

const lessonCols = `id, tags, stage, guidance, evidence, success_count, status, source, created, updated`

func scanLesson(row pgx.Row) (Lesson, error) {
	var l Lesson
	var ev []byte
	err := row.Scan(&l.ID, &l.Tags, &l.Stage, &l.Guidance, &ev, &l.SuccessCount, &l.Status, &l.Source, &l.Created, &l.Updated)
	if err == nil {
		_ = json.Unmarshal(ev, &l.Evidence)
	}
	return l, err
}

func (p *pgStore) Lessons(ctx context.Context, q Query) ([]Lesson, error) {
	var tags, status, ids any
	if len(q.Tags) > 0 {
		tags = q.Tags
	}
	if len(q.Status) > 0 {
		status = q.Status
	}
	if len(q.IDs) > 0 {
		ids = q.IDs
	}
	rows, err := p.pool.Query(ctx, `SELECT `+lessonCols+` FROM ip_lessons
		WHERE ($1::text[] IS NULL OR tags && $1::text[])
		  AND ($2::text[] IS NULL OR status = ANY($2::text[]))
		  AND ($3::text[] IS NULL OR id = ANY($3::text[]))
		ORDER BY id`, tags, status, ids)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []Lesson
	for rows.Next() {
		l, err := scanLesson(rows)
		if err != nil {
			return nil, err
		}
		out = append(out, l)
	}
	return out, rows.Err()
}

func (p *pgStore) Upsert(ctx context.Context, l Lesson) error {
	if l.ID == "" {
		l.ID = LessonID(l.Guidance, l.Tags)
	}
	tx, err := p.pool.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	var existing *Lesson
	cur, err := scanLesson(tx.QueryRow(ctx, `SELECT `+lessonCols+` FROM ip_lessons WHERE id = $1 FOR UPDATE`, l.ID))
	switch {
	case err == nil:
		existing = &cur
	case !errors.Is(err, pgx.ErrNoRows):
		return err
	}
	m := mergeLesson(existing, l)
	ev, _ := json.Marshal(m.Evidence)
	if _, err := tx.Exec(ctx, `INSERT INTO ip_lessons (`+lessonCols+`) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
		ON CONFLICT (id) DO UPDATE SET tags=$2, stage=$3, guidance=$4, evidence=$5, success_count=$6, status=$7, source=$8, updated=$10`,
		m.ID, m.Tags, m.Stage, m.Guidance, ev, m.SuccessCount, m.Status, m.Source, m.Created, m.Updated); err != nil {
		return err
	}
	return tx.Commit(ctx)
}

func (p *pgStore) setStatus(ctx context.Context, id, status string) error {
	q := `UPDATE ip_lessons SET status = $2, updated = now() WHERE id = $1`
	if status == StatusActive {
		q = `UPDATE ip_lessons SET status = $2, source = 'human', updated = now() WHERE id = $1`
	}
	tag, err := p.pool.Exec(ctx, q, id, status)
	if err != nil {
		return err
	}
	if tag.RowsAffected() == 0 {
		return fmt.Errorf("memory: lesson %s not found", id)
	}
	return nil
}

func (p *pgStore) Promote(ctx context.Context, id string) error {
	return p.setStatus(ctx, id, StatusActive)
}
func (p *pgStore) Retire(ctx context.Context, id string) error {
	return p.setStatus(ctx, id, StatusRetired)
}
