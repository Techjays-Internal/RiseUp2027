package memory

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"testing"
)

// PERF-08: a keyed write reads only what was appended since the last one, and sees what another
// store (process) appended in between.
func TestFileKeyIndexIncrementalAndShared(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	a, _ := OpenFile(dir)
	b, _ := OpenFile(dir)
	fa := a.(*fileStore)
	for i := range 20 {
		if ok, err := a.Record(ctx, Event{App: "x", RunID: "r", Kind: KindSpecEdit, Key: fmt.Sprintf("k%d", i)}); err != nil || !ok {
			t.Fatalf("record k%d: %v %v", i, ok, err)
		}
	}
	if ok, _ := a.Record(ctx, Event{Key: "k3"}); ok {
		t.Fatal("duplicate key recorded")
	}
	st, _ := os.Stat(fa.events())
	if fa.idx.size != st.Size() || len(fa.idx.keys) != 20 {
		t.Fatalf("index covers %d of %d bytes, %d keys", fa.idx.size, st.Size(), len(fa.idx.keys))
	}
	if ok, _ := b.Record(ctx, Event{Key: "k3"}); ok {
		t.Fatal("another store must see existing keys")
	}
	if ok, err := b.Record(ctx, Event{Key: "from-b"}); err != nil || !ok {
		t.Fatalf("record from b: %v %v", ok, err)
	}
	if ok, _ := a.Record(ctx, Event{Key: "from-b"}); ok {
		t.Fatal("a must see the key b appended")
	}
	// Unkeyed events are always recorded.
	if ok, _ := a.Record(ctx, Event{Summary: "no key"}); !ok {
		t.Fatal("unkeyed event not recorded")
	}
	evs, _ := a.Events(ctx, EventQuery{})
	if len(evs) != 22 {
		t.Fatalf("events = %d", len(evs))
	}
}

// An unterminated last line (a writer that died mid-line) is still matched, as a full rescan does.
func TestFileKeyIndexUnterminatedLine(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	if err := os.WriteFile(filepath.Join(dir, "events.jsonl"), []byte(`{"key":"k1"}`+"\n"+`{"key":"k2"}`), 0o600); err != nil {
		t.Fatal(err)
	}
	st, _ := OpenFile(dir)
	for _, k := range []string{"k1", "k2"} {
		if ok, _ := st.Record(ctx, Event{Key: k}); ok {
			t.Fatalf("%s already present", k)
		}
	}
}

// PERF-08: rotation keeps the newest events and never triggers at the default size in normal use.
func TestFileRotation(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	st, _ := OpenFileWith(dir, FileOptions{MaxEventBytes: 4000, KeepEvents: 10})
	other, _ := OpenFileWith(dir, FileOptions{MaxEventBytes: -1})
	for i := range 100 {
		if ok, err := st.Record(ctx, Event{App: "x", RunID: fmt.Sprintf("r%03d", i), Key: fmt.Sprintf("k%03d", i), Summary: "some summary text"}); err != nil || !ok {
			t.Fatalf("record %d: %v %v", i, ok, err)
		}
		if i == 5 { // another store builds its index before a rotation replaces the file
			if ok, _ := other.Record(ctx, Event{Key: "k003"}); ok {
				t.Fatal("k003 present before rotation")
			}
		}
	}
	fi, _ := os.Stat(filepath.Join(dir, "events.jsonl"))
	if fi.Size() > 4000 || fi.Mode().Perm() != 0o600 {
		t.Fatalf("events.jsonl %d bytes, mode %v", fi.Size(), fi.Mode().Perm())
	}
	evs, _ := st.Events(ctx, EventQuery{})
	// After a rotation at most KeepEvents remain, then new events append until the size limit triggers the
	// next rotation, so the final count depends on event size (timestamps differ by platform): assert the
	// guarantees, not an exact count.
	if len(evs) == 0 || len(evs) >= 100 || evs[len(evs)-1].RunID != "r099" {
		t.Fatalf("kept %d events (rotation must drop old ones and keep the newest), last %+v", len(evs), evs[len(evs)-1])
	}
	for i := 1; i < len(evs); i++ {
		if evs[i-1].RunID >= evs[i].RunID {
			t.Fatalf("order not kept: %s then %s", evs[i-1].RunID, evs[i].RunID)
		}
	}
	// Kept keys still dedupe, in this store and in one whose index predates the rotation.
	for _, s := range []Store{st, other} {
		if ok, _ := s.Record(ctx, Event{Key: "k099"}); ok {
			t.Fatal("kept key recorded twice")
		}
	}
	// Defaults: a long history is kept whole.
	def, _ := OpenFile(t.TempDir())
	for i := range 500 {
		def.Record(ctx, Event{App: "x", Key: fmt.Sprintf("k%d", i), Summary: "s"})
	}
	if evs, _ := def.Events(ctx, EventQuery{}); len(evs) != 500 {
		t.Fatalf("default options dropped events: %d", len(evs))
	}
}

// PERF-08: a rotation itself keeps at most KeepEvents, the newest ones, in order (deterministic: rotate called directly).
func TestRotateKeepsNewestEvents(t *testing.T) {
	ctx := context.Background()
	dir := t.TempDir()
	st, _ := OpenFileWith(dir, FileOptions{MaxEventBytes: -1})
	for i := range 30 {
		if _, err := st.Record(ctx, Event{App: "x", RunID: fmt.Sprintf("r%03d", i), Key: fmt.Sprintf("k%03d", i)}); err != nil {
			t.Fatal(err)
		}
	}
	f := st.(*fileStore)
	f.opts = FileOptions{MaxEventBytes: 1 << 20, KeepEvents: 7}
	if err := f.rotate(); err != nil {
		t.Fatal(err)
	}
	evs, _ := st.Events(ctx, EventQuery{})
	if len(evs) != 7 || evs[0].RunID != "r023" || evs[6].RunID != "r029" {
		t.Fatalf("kept %d events, first %s, last %s", len(evs), evs[0].RunID, evs[len(evs)-1].RunID)
	}
}
