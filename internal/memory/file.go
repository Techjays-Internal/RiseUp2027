package memory

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"syscall"
)

// fileStore keeps events in events.jsonl (append-only) and lessons in lessons.json.
// An advisory flock serialises writers across processes on the same machine.
type fileStore struct {
	dir string
	mu  sync.Mutex
}

// OpenFile opens (creating if needed) a file-backed memory at dir.
func OpenFile(dir string) (Store, error) {
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, err
	}
	return &fileStore{dir: dir}, nil
}

func (f *fileStore) Close() error { return nil }

func (f *fileStore) events() string  { return filepath.Join(f.dir, "events.jsonl") }
func (f *fileStore) lessons() string { return filepath.Join(f.dir, "lessons.json") }

// lock takes an exclusive advisory lock for cross-process safety.
func (f *fileStore) lock() (func(), error) {
	f.mu.Lock()
	lf, err := os.OpenFile(filepath.Join(f.dir, ".lock"), os.O_CREATE|os.O_RDWR, 0o600)
	if err != nil {
		f.mu.Unlock()
		return nil, err
	}
	if err := syscall.Flock(int(lf.Fd()), syscall.LOCK_EX); err != nil {
		_ = lf.Close()
		f.mu.Unlock()
		return nil, err
	}
	return func() {
		_ = syscall.Flock(int(lf.Fd()), syscall.LOCK_UN)
		_ = lf.Close()
		f.mu.Unlock()
	}, nil
}

func (f *fileStore) readEvents() ([]Event, error) {
	fh, err := os.Open(f.events())
	if errors.Is(err, os.ErrNotExist) {
		return nil, nil
	}
	if err != nil {
		return nil, err
	}
	defer fh.Close()
	var out []Event
	sc := bufio.NewScanner(fh)
	sc.Buffer(make([]byte, 1<<20), 1<<22)
	for sc.Scan() {
		var e Event
		if json.Unmarshal(sc.Bytes(), &e) == nil {
			out = append(out, e)
		}
	}
	return out, sc.Err()
}

func (f *fileStore) Record(_ context.Context, e Event) (bool, error) {
	unlock, err := f.lock()
	if err != nil {
		return false, err
	}
	defer unlock()
	e = redactEvent(e)
	if e.Key != "" {
		existing, err := f.readEvents()
		if err != nil {
			return false, err
		}
		for _, x := range existing {
			if x.Key == e.Key {
				return false, nil
			}
		}
	}
	b, err := json.Marshal(e)
	if err != nil {
		return false, err
	}
	fh, err := os.OpenFile(f.events(), os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o600)
	if err != nil {
		return false, err
	}
	defer fh.Close()
	_, err = fh.Write(append(b, '\n'))
	return err == nil, err
}

func (f *fileStore) Events(_ context.Context, q EventQuery) ([]Event, error) {
	unlock, err := f.lock()
	if err != nil {
		return nil, err
	}
	defer unlock()
	all, err := f.readEvents()
	if err != nil {
		return nil, err
	}
	var out []Event
	for _, e := range all {
		if (q.RunID == "" || e.RunID == q.RunID) && (q.App == "" || e.App == q.App) {
			out = append(out, e)
		}
	}
	if q.Limit > 0 && len(out) > q.Limit {
		out = out[len(out)-q.Limit:]
	}
	return out, nil
}

func (f *fileStore) readLessons() (map[string]Lesson, error) {
	b, err := os.ReadFile(f.lessons())
	if errors.Is(err, os.ErrNotExist) {
		return map[string]Lesson{}, nil
	}
	if err != nil {
		return nil, err
	}
	var list []Lesson
	if err := json.Unmarshal(b, &list); err != nil {
		return nil, fmt.Errorf("memory: %s: %w", f.lessons(), err)
	}
	m := map[string]Lesson{}
	for _, l := range list {
		m[l.ID] = l
	}
	return m, nil
}

func (f *fileStore) writeLessons(m map[string]Lesson) error {
	list := make([]Lesson, 0, len(m))
	for _, l := range m {
		list = append(list, l)
	}
	sort.Slice(list, func(i, j int) bool { return list[i].ID < list[j].ID })
	b, err := json.MarshalIndent(list, "", "  ")
	if err != nil {
		return err
	}
	tmp := f.lessons() + ".tmp"
	if err := os.WriteFile(tmp, b, 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, f.lessons())
}

func (f *fileStore) Lessons(_ context.Context, q Query) ([]Lesson, error) {
	unlock, err := f.lock()
	if err != nil {
		return nil, err
	}
	defer unlock()
	m, err := f.readLessons()
	if err != nil {
		return nil, err
	}
	var out []Lesson
	for _, l := range m {
		if matches(l, q) {
			out = append(out, l)
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].ID < out[j].ID })
	return out, nil
}

func (f *fileStore) Upsert(_ context.Context, l Lesson) error {
	if l.ID == "" {
		l.ID = LessonID(l.Guidance, l.Tags)
	}
	unlock, err := f.lock()
	if err != nil {
		return err
	}
	defer unlock()
	m, err := f.readLessons()
	if err != nil {
		return err
	}
	var existing *Lesson
	if x, ok := m[l.ID]; ok {
		existing = &x
	}
	m[l.ID] = mergeLesson(existing, l)
	return f.writeLessons(m)
}

func (f *fileStore) setStatus(id, status string) error {
	unlock, err := f.lock()
	if err != nil {
		return err
	}
	defer unlock()
	m, err := f.readLessons()
	if err != nil {
		return err
	}
	l, ok := m[id]
	if !ok {
		return fmt.Errorf("memory: lesson %s not found", id)
	}
	l.Status = status
	if status == StatusActive {
		l.Source = SourceHuman
	}
	m[id] = mergeLesson(&l, Lesson{})
	return f.writeLessons(m)
}

func (f *fileStore) Promote(_ context.Context, id string) error { return f.setStatus(id, StatusActive) }
func (f *fileStore) Retire(_ context.Context, id string) error  { return f.setStatus(id, StatusRetired) }
