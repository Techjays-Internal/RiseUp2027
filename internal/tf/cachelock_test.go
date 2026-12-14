package tf

import (
	"context"
	"testing"
	"time"
)

func TestPluginCacheLockIsExclusive(t *testing.T) {
	t.Setenv("TF_PLUGIN_CACHE_DIR", t.TempDir())
	unlock, err := lockPluginCache(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithTimeout(context.Background(), 1200*time.Millisecond)
	defer cancel()
	if _, err := lockPluginCache(ctx); err == nil {
		t.Fatal("second lock acquired while the first is held")
	}
	unlock()
	u2, err := lockPluginCache(context.Background())
	if err != nil {
		t.Fatal(err)
	}
	u2()
}
