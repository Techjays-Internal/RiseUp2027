// Package fsutil holds small filesystem helpers shared by the run-record writers: atomic file
// replacement, collision-free run directories and a cross-process advisory lock.
package fsutil

import (
	"context"
	"errors"
	"fmt"
	"io/fs"
	"os"
	"path/filepath"
	"syscall"
	"time"
)

// WriteAtomic replaces path with data so that readers see either the old or the new content,
// never a truncated file (an interrupted os.WriteFile leaves half-written JSON). It writes a
// temporary file in the same directory, fsyncs it, sets perm and renames it over path.
func WriteAtomic(path string, data []byte, perm fs.FileMode) (err error) {
	dir, base := filepath.Split(path)
	if dir == "" {
		dir = "."
	}
	f, err := os.CreateTemp(dir, "."+base+".tmp-*")
	if err != nil {
		return err
	}
	tmp := f.Name()
	defer func() {
		if err != nil {
			_ = f.Close()
			_ = os.Remove(tmp)
		}
	}()
	if err = f.Chmod(perm); err != nil {
		return err
	}
	if _, err = f.Write(data); err != nil {
		return err
	}
	if err = f.Sync(); err != nil {
		return err
	}
	if err = f.Close(); err != nil {
		return err
	}
	if err = os.Rename(tmp, path); err != nil {
		return err
	}
	syncDir(dir)
	return nil
}

// syncDir makes the rename durable where the platform supports fsync on a directory.
func syncDir(dir string) {
	if d, err := os.Open(dir); err == nil { // #nosec G304 -- directory of a path the caller chose
		_ = d.Sync()
		_ = d.Close()
	}
}

// MkdirUnique creates the directory parent/id with perm. When it already exists (another process
// started a run in the same second) it tries id-2, id-3, ... and returns the name it created.
// The parent directories are created as needed with the same perm.
func MkdirUnique(parent, id string, perm fs.FileMode) (string, error) {
	if err := os.MkdirAll(parent, perm); err != nil {
		return "", err
	}
	name := id
	for n := 2; ; n++ {
		err := os.Mkdir(filepath.Join(parent, name), perm)
		if err == nil {
			return name, nil
		}
		if !errors.Is(err, fs.ErrExist) {
			return "", err
		}
		if n > 1000 {
			return "", fmt.Errorf("run directory %s: too many runs with the same ID", filepath.Join(parent, id))
		}
		name = fmt.Sprintf("%s-%d", id, n)
	}
}

// lockPoll is how often Lock retries a held lock.
const lockPoll = 100 * time.Millisecond

// Lock takes an exclusive advisory lock (flock) on path, creating the file (0600) if needed, and
// returns the function that releases it. It waits while another process or goroutine holds the
// lock, until ctx is done. Where locking is unsupported it proceeds unlocked, like the Terraform
// plugin-cache lock (internal/tf/cachelock.go). Hold it only for short critical sections.
func Lock(ctx context.Context, path string) (func(), error) {
	if err := os.MkdirAll(filepath.Dir(path), 0o700); err != nil {
		return func() {}, nil
	}
	f, err := os.OpenFile(path, os.O_CREATE|os.O_RDWR, 0o600) // #nosec G304 -- lock file chosen by the caller
	if err != nil {
		return func() {}, nil
	}
	for {
		err = syscall.Flock(int(f.Fd()), syscall.LOCK_EX|syscall.LOCK_NB) // #nosec G115 -- file descriptor fits in int
		if err == nil {
			return func() { _ = syscall.Flock(int(f.Fd()), syscall.LOCK_UN); _ = f.Close() }, nil // #nosec G115
		}
		if !errors.Is(err, syscall.EWOULDBLOCK) {
			_ = f.Close()
			return func() {}, nil // locking unsupported here: proceed unlocked
		}
		select {
		case <-ctx.Done():
			_ = f.Close()
			return func() {}, ctx.Err()
		case <-time.After(lockPoll):
		}
	}
}
