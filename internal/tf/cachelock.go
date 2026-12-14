package tf

import (
	"context"
	"errors"
	"os"
	"path/filepath"
	"syscall"
	"time"
)

// lockPluginCache serialises `terraform init` across processes that share the provider cache.
// Terraform's plugin cache is not safe for concurrent installs: two inits writing the same
// provider (the AWS one is ~770 MB) let one process execute a half-written binary ("Failed to read
// any lines from plugin's stdout"), seen when four deployments ran in parallel on 2026-12-05.
// The returned function releases the lock. If locking is unsupported, it proceeds unlocked.
func lockPluginCache(ctx context.Context) (func(), error) {
	dir := PluginCacheDir()
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return func() {}, nil
	}
	f, err := os.OpenFile(filepath.Join(dir, ".infra-pilot-init.lock"), os.O_CREATE|os.O_RDWR, 0o600) // #nosec G304 -- fixed name in the cache dir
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
		case <-time.After(500 * time.Millisecond):
		}
	}
}
