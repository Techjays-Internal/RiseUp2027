package memory

import (
	"context"
	"os"
	"testing"
)

// TestPostgresStoreContract runs the store contract against a real PostgreSQL.
// Set INFRA_PILOT_TEST_PG to a postgres:// URL (e.g. a throwaway `docker run postgres:19-alpine`).
func TestPostgresStoreContract(t *testing.T) {
	url := os.Getenv("INFRA_PILOT_TEST_PG")
	if url == "" {
		t.Skip("INFRA_PILOT_TEST_PG not set")
	}
	ctx := context.Background()
	st, err := OpenPostgres(ctx, url)
	if err != nil {
		t.Fatal(err)
	}
	defer st.Close()
	pg := st.(*pgStore)
	if _, err := pg.pool.Exec(ctx, "TRUNCATE ip_events, ip_lessons"); err != nil {
		t.Fatal(err)
	}
	storeContract(t, st)
	// schema migration is idempotent (second open on an existing schema)
	st2, err := OpenPostgres(ctx, url)
	if err != nil {
		t.Fatal(err)
	}
	st2.Close()
}
