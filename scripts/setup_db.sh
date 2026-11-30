#!/usr/bin/env bash
# Loads a pinned version of the public Pagila sample database and creates a read-only role
# for the agent. Re-runnable: drops and recreates the database each time, so every eval run
# sees identical data (the "frozen eval DB").
#
# Usage: AGENT_RO_PASSWORD=... scripts/setup_db.sh
# Requires: a running PostgreSQL 14+ and psql on PATH, connecting as a superuser by default.
set -euo pipefail

PAGILA_COMMIT="e0e35a666f31a786b9d3c06cb83799fc46db25d4"  # Oct 2024; later commits need PostgreSQL 18
DB_NAME="${DB_NAME:-pagila}"
RO_ROLE="${RO_ROLE:-agent_ro}"
: "${AGENT_RO_PASSWORD:?set AGENT_RO_PASSWORD}"

CACHE_DIR="$(cd "$(dirname "$0")/.." && pwd)/.cache/pagila-${PAGILA_COMMIT:0:7}"
BASE_URL="https://raw.githubusercontent.com/devrimgunduz/pagila/${PAGILA_COMMIT}"
mkdir -p "$CACHE_DIR"
for f in pagila-schema.sql pagila-data.sql; do
  [ -s "$CACHE_DIR/$f" ] || curl -fsSL "$BASE_URL/$f" -o "$CACHE_DIR/$f"
done

psql -v ON_ERROR_STOP=1 -d postgres -q -c "DROP DATABASE IF EXISTS ${DB_NAME} WITH (FORCE);"
psql -v ON_ERROR_STOP=1 -d postgres -q -c "CREATE DATABASE ${DB_NAME};"
# The upstream dump assigns ownership to a "postgres" role that may not exist (e.g. Homebrew
# installs); drop those lines so objects belong to whoever runs this script.
sed '/OWNER TO/d' "$CACHE_DIR/pagila-schema.sql" | psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -q >/dev/null
sed '/OWNER TO/d' "$CACHE_DIR/pagila-data.sql"   | psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -q >/dev/null

# Read-only role: SELECT only, read-only transactions, and a hard query timeout.
psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -q <<SQL
DO \$\$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = '${RO_ROLE}') THEN
    CREATE ROLE ${RO_ROLE} LOGIN;
  END IF;
END \$\$;
ALTER ROLE ${RO_ROLE} WITH LOGIN PASSWORD '${AGENT_RO_PASSWORD}';
REVOKE ALL ON DATABASE ${DB_NAME} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${DB_NAME} TO ${RO_ROLE};
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO ${RO_ROLE};
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ${RO_ROLE};
ALTER ROLE ${RO_ROLE} IN DATABASE ${DB_NAME} SET default_transaction_read_only = on;
ALTER ROLE ${RO_ROLE} IN DATABASE ${DB_NAME} SET statement_timeout = '5s';
SQL

echo "Loaded Pagila @ ${PAGILA_COMMIT:0:7} into '${DB_NAME}'; read-only role '${RO_ROLE}' ready."
