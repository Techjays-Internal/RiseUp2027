package memory

import (
	"bufio"
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"sort"
	"sync"
	"syscall"
)

// Default event-log rotation: events.jsonl is rotated only when it grows past
// DefaultMaxEventBytes, keeping the newest DefaultKeepEvents events (and at most half of
// DefaultMaxEventBytes, so a rotation is not followed by another on the next write). A
// deployment records a few events per run: normal use never reaches the limit.
const (
	DefaultMaxEventBytes int64 = 64 << 20
	DefaultKeepEvents          = 50000
)

// FileOptions tune the file-backed memory. Zero values take the defaults; a negative
// MaxEventBytes turns rotation off.
type FileOptions struct {
	MaxEventBytes int64 // rotate events.jsonl when it grows past this many bytes
	KeepEvents    int   // events kept by a rotation (the newest)
}

// fileStore keeps events in events.jsonl (append-only) and lessons in lessons.json.
// An advisory flock serialises writers across processes on the same machine.
type fileStore struct {
	dir  string
	mu   sync.Mutex
	opts FileOptions
	idx  keyIndex // event keys, so a keyed Record does not rescan events.jsonl (PERF-08)
}

// keyIndex is the set of event keys in events.jsonl up to size bytes of the file described by
// fi. It is brought up to date under the lock: only lines appended since (by this or another
// process) are read; a different or shorter file (rotated, replaced) is read again in full.
type keyIndex struct {
	keys map[string]struct{}
	fi   os.FileInfo
	size int64
	tail string // key of an unterminated last line (not covered by size)
}

// has reports whether an event with key k is in the file.
func (x *keyIndex) has(k string) bool {
	_, ok := x.keys[k]
	return ok || (x.tail != "" && x.tail == k)
}

// lineKey is the key of one events.jsonl line ("" for a line that is not an event, as
// readEvents skips it).
func lineKey(line []byte) string {
	if len(bytes.TrimSpace(line)) == 0 {
		return ""
	}
	var e Event
	if json.Unmarshal(line, &e) != nil {
		return ""
	}
	return e.Key
}

// OpenFile opens (creating if needed) a file-backed memory at dir with the default options.
func OpenFile(dir string) (Store, error) { return OpenFileWith(dir, FileOptions{}) }

// OpenFileWith opens (creating if needed) a file-backed memory at dir.
func OpenFileWith(dir string, o FileOptions) (Store, error) {
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return nil, err
	}
	if o.MaxEventBytes == 0 {
		o.MaxEventBytes = DefaultMaxEventBytes
	}
	if o.KeepEvents <= 0 {
		o.KeepEvents = DefaultKeepEvents
	}
	return &fileStore{dir: dir, opts: o}, nil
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

// syncIndex brings the key index up to date with events.jsonl (call under the lock).
func (f *fileStore) syncIndex() error {
	fh, err := os.Open(f.events())
	if errors.Is(err, os.ErrNotExist) {
		f.idx = keyIndex{keys: map[string]struct{}{}}
		return nil
	}
	if err != nil {
		return err
	}
	defer fh.Close()
	fi, err := fh.Stat()
	if err != nil {
		return err
	}
	if f.idx.keys == nil || f.idx.fi == nil || !os.SameFile(f.idx.fi, fi) || fi.Size() < f.idx.size {
		f.idx = keyIndex{keys: map[string]struct{}{}}
	}
	f.idx.fi = fi
	f.idx.tail = ""
	if fi.Size() == f.idx.size {
		return nil
	}
	if _, err := fh.Seek(f.idx.size, io.SeekStart); err != nil {
		return err
	}
	r := bufio.NewReaderSize(fh, 1<<16)
	for {
		line, err := r.ReadBytes('\n')
		if errors.Is(err, io.EOF) {
			// An unterminated last line counts as it is now, and is read again with what
			// follows it (as a full rescan would).
			f.idx.tail = lineKey(line)
			return nil
		}
		if err != nil {
			return err
		}
		f.idx.size += int64(len(line))
		if k := lineKey(line); k != "" {
			f.idx.keys[k] = struct{}{}
		}
	}
}

func (f *fileStore) Record(_ context.Context, e Event) (bool, error) {
	unlock, err := f.lock()
	if err != nil {
		return false, err
	}
	defer unlock()
	e = redactEvent(e)
	if e.Key != "" {
		if err := f.syncIndex(); err != nil {
			f.idx = keyIndex{}
			return false, err
		}
		if f.idx.has(e.Key) {
			return false, nil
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
	_, err = fh.Write(append(b, '\n'))
	var size int64 = -1
	if fi, serr := fh.Stat(); serr == nil {
		size = fi.Size()
	}
	_ = fh.Close()
	if err != nil {
		f.idx = keyIndex{} // unknown state: rebuild on the next keyed write
		return false, err
	}
	if f.opts.MaxEventBytes > 0 && size > f.opts.MaxEventBytes {
		if err := f.rotate(); err != nil {
			return true, fmt.Errorf("memory: event recorded, but rotating %s failed: %w", f.events(), err)
		}
	}
	return true, nil
}

// rotate keeps the newest events of events.jsonl (KeepEvents, at most half of MaxEventBytes)
// and replaces the file atomically (call under the lock). Lines are kept byte for byte.
func (f *fileStore) rotate() error {
	b, err := os.ReadFile(f.events())
	if err != nil {
		return err
	}
	lines := bytes.SplitAfter(b, []byte("\n"))
	budget := f.opts.MaxEventBytes / 2
	var kept int64
	start, n := len(lines), 0
	for i := len(lines) - 1; i >= 0; i-- {
		l := lines[i]
		if len(bytes.TrimSpace(l)) == 0 {
			continue
		}
		if n >= f.opts.KeepEvents || (n > 0 && kept+int64(len(l)) > budget) {
			break
		}
		kept += int64(len(l))
		n++
		start = i
	}
	tmp := f.events() + ".tmp"
	if err := os.WriteFile(tmp, bytes.Join(lines[start:], nil), 0o600); err != nil {
		return err
	}
	f.idx = keyIndex{} // keys of dropped events are forgotten with them
	return os.Rename(tmp, f.events())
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
