"""Verify that the model gateway and the database connection in .env both work."""

import os
import sys

import openai
import psycopg
from dotenv import load_dotenv

from pepsight.db.connection import connect
from pepsight.llm import make_client, model_config

REQUIRED_VARS = (
    "PEPSIGHT_BASE_URL",
    "PEPSIGHT_API_KEY",
    "PEPSIGHT_MODEL",
    "DATABASE_HOST",
    "DATABASE_NAME",
    "DATABASE_USER",
    "DATABASE_PASS",
)


def check_vars() -> bool:
    missing = [name for name in REQUIRED_VARS if not os.getenv(name)]
    if missing:
        print(f"[FAIL] .env missing: {', '.join(missing)}")
        return False
    print("[ OK ] .env has all required variables")
    return True


def check_model() -> bool:
    config = model_config()
    try:
        response = make_client().chat.completions.create(
            model=config.model,
            messages=[{"role": "user", "content": "Reply with the word: ready"}],
            reasoning_effort="low",
        )
    except openai.APIConnectionError:
        print(
            f"[FAIL] cannot reach {os.environ['PEPSIGHT_BASE_URL']} - "
            "start subAPI with scripts/start-subapi.sh"
        )
        return False
    except openai.APIError as exc:
        print(f"[FAIL] model call to {config.model}: {exc}")
        return False
    reply = (response.choices[0].message.content or "").strip()
    print(f"[ OK ] model {config.model} replied: {reply!r}")
    return True


def check_database() -> bool:
    try:
        with connect() as conn:
            table_count = conn.execute(
                "SELECT count(*) FROM information_schema.tables "
                "WHERE table_schema = 'public'"
            ).fetchone()[0]
            can_write = conn.execute(
                "SELECT bool_or(has_table_privilege(c.oid, 'INSERT')) "
                "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r'"
            ).fetchone()[0]
    except psycopg.Error as exc:
        print(f"[FAIL] database connection: {exc}")
        return False
    print(f"[ OK ] database reachable, {table_count} tables in public schema")
    if can_write:
        print("[WARN] this database user can INSERT - use a read-only role")
    return True


def main() -> int:
    load_dotenv()
    if not check_vars():
        return 1
    results = [check_model(), check_database()]
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
