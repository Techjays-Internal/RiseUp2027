"""SQLite store. Every write takes its timestamps from the caller; nothing here reads the clock.

Every user table has a `user_id` column and every method takes the user first. The
nutrition cache is shared: a food's calories don't depend on who ate it.

A user exists while they have a profile row. Only create_user makes one; every per-user write
checks for it in its own transaction and raises UnknownUser when it is gone, so a live session
that outlives "delete my data" cannot write the user back.

Opening a Week 1 database migrates it in place: its rows become `demo-user`'s. That id is not
one the server accepts, so the first user created on such an install inherits those rows.
"""

import json
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path

LEGACY_USER = "demo-user"
MEMORY_KINDS = ("habit", "preference", "allergy", "goal", "fact")
MEMORY_MAX_CHARS = 200
WATER_ML_MIN, WATER_ML_MAX = 50, 2000
WATER_GOAL_ML_MIN, WATER_GOAL_ML_MAX = 500, 5000
NAME_MAX_CHARS = 60
NOTE_MAX_CHARS = 200  # diet, allergies
PROFILE_DEFAULTS = {
    "name": None,
    "water_goal_ml": 2000,
    "wake_time": "07:00",
    "sleep_time": "23:00",
    "diet": None,
    "allergies": None,
}
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_RECENT_ROWS = 100  # how far back nudge_snapshot looks for the last meal or drink
NUDGE_MAX_AGE = timedelta(hours=3)  # an unanswered nudge older than this has expired

SCHEMA = [
    """create table if not exists profile (
      user_id text primary key,
      name text,
      water_goal_ml integer not null default 2000,
      wake_time text not null default '07:00',
      sleep_time text not null default '23:00',
      diet text,
      allergies text
    )""",
    """create table if not exists meals (
      id integer primary key,
      user_id text not null,
      eaten_at text not null,
      logged_at text not null,
      source text not null,
      label text not null,
      kcal_low integer not null,
      kcal_high integer not null,
      confidence text
    )""",
    """create table if not exists meal_items (
      id integer primary key,
      meal_id integer not null references meals(id) on delete cascade,
      user_id text not null,
      food_name text not null,
      grams real not null,
      kcal_low integer not null,
      kcal_high integer not null,
      fdc_id integer
    )""",
    """create table if not exists water_logs (
      id integer primary key,
      user_id text not null,
      drank_at text not null,
      ml integer not null
    )""",
    """create table if not exists symptoms (
      id integer primary key,
      user_id text not null,
      meal_id integer references meals(id),
      reported_at text not null,
      text text not null,
      severity integer
    )""",
    """create table if not exists memories (
      id integer primary key,
      user_id text not null,
      kind text not null,
      text text not null,
      created_at text not null
    )""",
    """create table if not exists nudges (
      id integer primary key,
      user_id text not null,
      kind text not null,
      key text not null,
      text text not null,
      actions text not null default '[]',
      created_at text not null,
      answered_at text,
      action text,
      unique (user_id, key)
    )""",
    """create table if not exists nutrition_cache (
      query text primary key,
      row_json text not null
    )""",
    "create index if not exists meals_by_user on meals(user_id, eaten_at)",
    "create index if not exists meal_items_by_meal on meal_items(meal_id)",
    "create index if not exists water_by_user on water_logs(user_id, drank_at)",
    "create index if not exists memories_by_user on memories(user_id, created_at)",
    "create index if not exists nudges_by_user on nudges(user_id, created_at)",
]

# Week 1 tables that only need a user_id column; their rows become LEGACY_USER's.
_ADD_USER_ID = ("meals", "meal_items", "water_logs", "symptoms")
# LEGACY_USER's rows that the first user of an upgraded install inherits (besides the profile).
_LEGACY_ROWS = ("meals", "meal_items", "water_logs", "memories", "symptoms", "nudges")


class UnknownUser(LookupError):
    """A write for a user with no profile row: never created, or deleted (maybe mid-session)."""


def _norm_foods(names: list[str]) -> list[str]:
    return sorted(n.strip().lower() for n in names)


def _norm_text(text: str) -> str:
    return " ".join(str(text).split())


def _priced_rows(items: list[dict]) -> list[tuple]:
    # Coerce everything before writing, so a bad item fails before anything is saved.
    return [
        (str(i["food"]), float(i["grams"]), int(i["kcal_low"]), int(i["kcal_high"]), i.get("fdc_id"))
        for i in items
    ]


def _check_profile_field(field: str, value):
    if field not in PROFILE_DEFAULTS:
        raise ValueError(f"unknown profile field: {field}")
    if field == "water_goal_ml":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("water_goal_ml must be a whole number of ml")
        if not WATER_GOAL_ML_MIN <= value <= WATER_GOAL_ML_MAX:
            raise ValueError(f"water_goal_ml must be {WATER_GOAL_ML_MIN}-{WATER_GOAL_ML_MAX} ml")
        return value
    if field in ("wake_time", "sleep_time"):
        if not isinstance(value, str) or not _HHMM.match(value.strip()):
            raise ValueError(f"{field} must be 24-hour HH:MM, like 07:00")
        return value.strip()
    # name, diet, allergies: optional short text
    if value is None:
        return None
    text = _norm_text(value)
    limit = NAME_MAX_CHARS if field == "name" else NOTE_MAX_CHARS
    if len(text) > limit:
        raise ValueError(f"{field} must be at most {limit} characters")
    return text or None


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("pragma foreign_keys = on")
        # Overwrite deleted rows, so "delete my data" leaves nothing readable in free pages.
        self.conn.execute("pragma secure_delete = on")
        # One connection, used from the event loop and maybe worker threads: every call
        # takes the lock, so transactions never interleave.
        self._lock = threading.RLock()
        try:
            self._migrate()
        except BaseException:
            self.conn.close()
            raise

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            self.conn.execute("begin immediate")
            try:
                yield self.conn
            except BaseException:
                self.conn.execute("rollback")
                raise
            self.conn.execute("commit")

    def _all(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self.conn.execute(sql, params).fetchall()

    def _one(self, sql: str, params: tuple = ()) -> sqlite3.Row | None:
        with self._lock:
            return self.conn.execute(sql, params).fetchone()

    @staticmethod
    def _require_user(c: sqlite3.Connection, user_id: str) -> None:
        """Inside a write transaction: UnknownUser unless the user has a profile row."""
        if c.execute("select 1 from profile where user_id = ?", (user_id,)).fetchone() is None:
            raise UnknownUser("no such user (never created, or their data was deleted)")

    # --- schema ----------------------------------------------------------
    def _columns(self, table: str) -> set[str] | None:
        rows = self.conn.execute(f"pragma table_info({table})").fetchall()
        return {r["name"] for r in rows} if rows else None

    def _migrate(self) -> None:
        """Create the schema, or bring a Week 1 database up to it, in one transaction."""
        with self._tx() as c:
            for table in _ADD_USER_ID:
                cols = self._columns(table)
                if cols is not None and "user_id" not in cols:
                    c.execute(f"alter table {table} add column user_id text not null default '{LEGACY_USER}'")
            # Week 1 profile (a single row) and nudges (a global unique key) have the wrong
            # keys for per-user data: move them aside, create the new tables, copy across.
            old_profile = self._columns("profile")
            old_profile = old_profile if old_profile and "user_id" not in old_profile else None
            if old_profile:
                c.execute("alter table profile rename to profile_week1")
            old_nudges = self._columns("nudges")
            old_nudges = old_nudges if old_nudges and "user_id" not in old_nudges else None
            if old_nudges:
                c.execute("alter table nudges rename to nudges_week1")
            for stmt in SCHEMA:
                c.execute(stmt)
            if old_profile:
                c.execute(
                    "insert into profile(user_id, water_goal_ml, wake_time, sleep_time, diet, allergies) "
                    "select ?, water_goal_glasses * 250, wake_time, sleep_time, dietary_preferences, "
                    "allergies from profile_week1",
                    (LEGACY_USER,),
                )
                c.execute("drop table profile_week1")
            if old_nudges:
                c.execute(
                    "insert into nudges(user_id, kind, key, text, created_at, answered_at, action) "
                    "select ?, kind, idempotency_key, coalesce(text, ''), due_at, "
                    "case when outcome is null then null else coalesce(sent_at, due_at) end, outcome "
                    "from nudges_week1",
                    (LEGACY_USER,),
                )
                c.execute("drop table nudges_week1")

    # --- meals -----------------------------------------------------------
    def add_meal(
        self,
        user_id: str,
        eaten_at: datetime,
        logged_at: datetime,
        label: str,
        source: str,
        items: list[dict],
        confidence: str | None = None,
    ) -> int:
        rows = _priced_rows(items)
        with self._tx() as c:
            self._require_user(c, user_id)
            cur = c.execute(
                "insert into meals(user_id, eaten_at, logged_at, source, label, kcal_low, kcal_high, "
                "confidence) values (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    user_id,
                    eaten_at.isoformat(),
                    logged_at.isoformat(),
                    source,
                    label,
                    sum(r[2] for r in rows),
                    sum(r[3] for r in rows),
                    confidence,
                ),
            )
            meal_id = int(cur.lastrowid or 0)
            self._insert_items(c, user_id, meal_id, rows)
        return meal_id

    @staticmethod
    def _insert_items(c: sqlite3.Connection, user_id: str, meal_id: int, rows: list[tuple]) -> None:
        c.executemany(
            "insert into meal_items(meal_id, user_id, food_name, grams, kcal_low, kcal_high, fdc_id) "
            "values (?, ?, ?, ?, ?, ?, ?)",
            [(meal_id, user_id, *r) for r in rows],
        )

    def update_meal(self, user_id: str, meal_id: int, items: list[dict], confidence: str | None) -> bool:
        """Replace a logged meal's items and totals (a re-estimate). False if it isn't the user's."""
        rows = _priced_rows(items)
        with self._tx() as c:
            self._require_user(c, user_id)
            cur = c.execute(
                "update meals set kcal_low = ?, kcal_high = ?, confidence = ? where id = ? and user_id = ?",
                (sum(r[2] for r in rows), sum(r[3] for r in rows), confidence, meal_id, user_id),
            )
            if cur.rowcount == 0:
                return False
            c.execute("delete from meal_items where meal_id = ?", (meal_id,))
            self._insert_items(c, user_id, meal_id, rows)
        return True

    def _items(self, meal_id: int) -> list[dict]:
        rows = self._all(
            "select food_name, grams, kcal_low, kcal_high, fdc_id from meal_items "
            "where meal_id = ? order by id",
            (meal_id,),
        )
        return [
            {
                "food": r["food_name"],
                "grams": r["grams"],
                "kcal_low": r["kcal_low"],
                "kcal_high": r["kcal_high"],
                "fdc_id": r["fdc_id"],
            }
            for r in rows
        ]

    def meals_on(self, user_id: str, day: date) -> list[dict]:
        with self._lock:
            rows = self._all(
                "select id, eaten_at, logged_at, source, label, kcal_low, kcal_high, confidence from meals "
                "where user_id = ? and substr(eaten_at, 1, 10) = ? order by eaten_at",
                (user_id, day.isoformat()),
            )
            return [{**dict(r), "items": self._items(r["id"])} for r in rows]

    def find_recent_duplicate(self, user_id: str, food_names: list[str], since: datetime) -> int | None:
        target = _norm_foods(food_names)
        with self._lock:
            rows = self._all(
                "select id, logged_at from meals where user_id = ? order by id desc limit 20", (user_id,)
            )
            for r in rows:
                if datetime.fromisoformat(r["logged_at"]) < since:
                    continue
                if _norm_foods([i["food"] for i in self._items(r["id"])]) == target:
                    return r["id"]
        return None

    def today_summary(self, user_id: str, day: date) -> dict:
        with self._lock:
            meals = self.meals_on(user_id, day)
            return {
                "date": day.isoformat(),
                "meals": meals,
                "kcal_low": sum(m["kcal_low"] for m in meals),
                "kcal_high": sum(m["kcal_high"] for m in meals),
                "water_ml": self._water_on(user_id, day),
                "water_goal_ml": self.get_profile(user_id)["water_goal_ml"],
            }

    # --- water -----------------------------------------------------------
    def add_water(self, user_id: str, drank_at: datetime, ml: int) -> int:
        if isinstance(ml, bool) or not isinstance(ml, int) or not WATER_ML_MIN <= ml <= WATER_ML_MAX:
            raise ValueError(f"ml must be a whole number from {WATER_ML_MIN} to {WATER_ML_MAX}")
        with self._tx() as c:
            self._require_user(c, user_id)
            cur = c.execute(
                "insert into water_logs(user_id, drank_at, ml) values (?, ?, ?)",
                (user_id, drank_at.isoformat(), ml),
            )
        return int(cur.lastrowid or 0)

    def _water_on(self, user_id: str, day: date) -> int:
        row = self._one(
            "select coalesce(sum(ml), 0) from water_logs where user_id = ? and substr(drank_at, 1, 10) = ?",
            (user_id, day.isoformat()),
        )
        return int(row[0]) if row else 0

    # --- profile ---------------------------------------------------------
    def create_user(self, user_id: str, name: str | None) -> dict:
        """Register a new user (only POST /api/users does this) and return their profile.

        On an upgraded Week 1 install (no users yet, but LEGACY_USER rows) the new user
        inherits those rows and the Week 1 profile settings, in the same transaction. Raises
        sqlite3.IntegrityError if the user already exists.
        """
        clean = _check_profile_field("name", name)
        with self._tx() as c:
            first = (
                c.execute("select 1 from profile where user_id != ? limit 1", (LEGACY_USER,)).fetchone()
                is None
            )
            c.execute("insert into profile(user_id, name) values (?, ?)", (user_id, clean))
            if first and user_id != LEGACY_USER:
                self._adopt_legacy_rows(c, user_id)
        return self.get_profile(user_id)

    @staticmethod
    def _adopt_legacy_rows(c: sqlite3.Connection, user_id: str) -> None:
        settings = c.execute(
            "select water_goal_ml, wake_time, sleep_time, diet, allergies from profile where user_id = ?",
            (LEGACY_USER,),
        ).fetchone()
        if settings is not None:
            c.execute(
                "update profile set water_goal_ml = ?, wake_time = ?, sleep_time = ?, diet = ?, "
                "allergies = ? where user_id = ?",
                (*settings, user_id),
            )
            c.execute("delete from profile where user_id = ?", (LEGACY_USER,))
        for table in _LEGACY_ROWS:
            c.execute(f"update {table} set user_id = ? where user_id = ?", (user_id, LEGACY_USER))  # noqa: S608

    def get_profile(self, user_id: str) -> dict:
        row = self._one(
            "select name, water_goal_ml, wake_time, sleep_time, diet, allergies from profile "
            "where user_id = ?",
            (user_id,),
        )
        return dict(row) if row else dict(PROFILE_DEFAULTS)

    def update_profile(self, user_id: str, **fields) -> dict:
        """Set the given fields (others keep their value) and return the profile.

        Raises ValueError for an unknown field or a bad value, and UnknownUser for a user
        that does not exist (it never creates one); either way it changes nothing.
        """
        clean = {k: _check_profile_field(k, v) for k, v in fields.items()}
        with self._tx() as c:
            self._require_user(c, user_id)
            for field, value in clean.items():  # field names are checked against PROFILE_DEFAULTS
                c.execute(f"update profile set {field} = ? where user_id = ?", (value, user_id))  # noqa: S608
        return self.get_profile(user_id)

    def has_user(self, user_id: str) -> bool:
        """True when the user has a profile row (was created and not deleted)."""
        return self._one("select 1 from profile where user_id = ?", (user_id,)) is not None

    def known_users(self) -> list[str]:
        """Users with a profile row (everyone create_user registered and who has not deleted
        their data). The unclaimed Week 1 user is left out: nobody can reach it."""
        return [
            r[0]
            for r in self._all(
                "select user_id from profile where user_id != ? order by user_id", (LEGACY_USER,)
            )
        ]

    # --- memories --------------------------------------------------------
    def add_memory(self, user_id: str, kind: str, text: str, at: datetime) -> int:
        """Save something worth remembering; the same text twice keeps the first one."""
        if kind not in MEMORY_KINDS:
            raise ValueError(f"kind must be one of {', '.join(MEMORY_KINDS)}")
        clean = _norm_text(text)
        if not clean:
            raise ValueError("text must not be empty")
        if len(clean) > MEMORY_MAX_CHARS:
            raise ValueError(f"text must be at most {MEMORY_MAX_CHARS} characters")
        with self._tx() as c:
            self._require_user(c, user_id)
            same = c.execute(
                "select id from memories where user_id = ? and lower(text) = lower(?)", (user_id, clean)
            ).fetchone()
            if same:
                return int(same[0])
            cur = c.execute(
                "insert into memories(user_id, kind, text, created_at) values (?, ?, ?, ?)",
                (user_id, kind, clean, at.isoformat()),
            )
        return int(cur.lastrowid or 0)

    def memories(self, user_id: str) -> list[dict]:
        """Newest first."""
        rows = self._all(
            "select id, kind, text, created_at from memories where user_id = ? "
            "order by created_at desc, id desc",
            (user_id,),
        )
        return [dict(r) for r in rows]

    def delete_memory(self, user_id: str, memory_id: int) -> bool:
        with self._tx() as c:
            cur = c.execute("delete from memories where id = ? and user_id = ?", (memory_id, user_id))
        return cur.rowcount > 0

    # --- everything ------------------------------------------------------
    def delete_user_data(self, user_id: str) -> None:
        with self._tx() as c:
            for table in ("symptoms", "meal_items", "meals", "water_logs", "memories", "nudges", "profile"):
                c.execute(f"delete from {table} where user_id = ?", (user_id,))  # noqa: S608

    # --- nudges ----------------------------------------------------------
    def add_nudge(
        self, user_id: str, kind: str, key: str, text: str, actions: list[str], at: datetime
    ) -> int | None:
        """Store a nudge. None when the user already has one with this key (it is a repeat), or
        no longer exists."""
        with self._tx() as c:
            if c.execute("select 1 from profile where user_id = ?", (user_id,)).fetchone() is None:
                return None
            cur = c.execute(
                "insert into nudges(user_id, kind, key, text, actions, created_at) values (?, ?, ?, ?, ?, ?) "
                "on conflict(user_id, key) do nothing",
                (user_id, kind, key, text, json.dumps(list(actions)), at.isoformat()),
            )
        return int(cur.lastrowid) if cur.rowcount else None

    def pending_nudges(self, user_id: str, now: datetime, max_age: timedelta = NUDGE_MAX_AGE) -> list[dict]:
        """Unanswered nudges created at most max_age before now, oldest first. Older ones have
        expired: "time for lunch?" is no use at dinner."""
        rows = self._all(
            "select id, kind, text, actions, created_at from nudges "
            "where user_id = ? and answered_at is null order by created_at, id",
            (user_id,),
        )
        # Timestamps carry their own UTC offsets, so compare them as datetimes, not strings.
        since = now - max_age
        return [
            {**dict(r), "actions": json.loads(r["actions"])}
            for r in rows
            if datetime.fromisoformat(r["created_at"]) >= since
        ]

    def answer_nudge(self, user_id: str, nudge_id: int, action: str, at: datetime) -> bool:
        """Record the user's answer. False if the nudge isn't theirs or was already answered."""
        with self._tx() as c:
            cur = c.execute(
                "update nudges set answered_at = ?, action = ? "
                "where id = ? and user_id = ? and answered_at is null",
                (at.isoformat(), action, nudge_id, user_id),
            )
        return cur.rowcount > 0

    def _latest(self, sql: str, user_id: str) -> datetime | None:
        # Timestamps carry their own UTC offsets, so compare them as datetimes, not strings.
        times = [datetime.fromisoformat(r[0]) for r in self._all(sql, (user_id, _RECENT_ROWS))]
        return max(times, default=None)

    def nudge_snapshot(self, user_id: str, now: datetime) -> dict:
        """Everything the proactive engine needs to decide on nudges for this user."""
        today = now.date().isoformat()
        with self._lock:
            meals_today = self._one(
                "select count(*) from meals where user_id = ? and substr(eaten_at, 1, 10) = ?",
                (user_id, today),
            )
            nudges = self._all(
                "select kind, key, created_at from nudges "
                "where user_id = ? and substr(created_at, 1, 10) = ? order by created_at, id",
                (user_id, today),
            )
            return {
                "profile": self.get_profile(user_id),
                "last_meal_at": self._latest(
                    "select eaten_at from meals where user_id = ? order by id desc limit ?", user_id
                ),
                "meals_today": int(meals_today[0]) if meals_today else 0,
                "water_ml_today": self._water_on(user_id, now.date()),
                "last_water_at": self._latest(
                    "select drank_at from water_logs where user_id = ? order by id desc limit ?", user_id
                ),
                "nudges_today": [
                    {
                        "kind": r["kind"],
                        "key": r["key"],
                        "created_at": datetime.fromisoformat(r["created_at"]),
                    }
                    for r in nudges
                ],
            }

    # --- nutrition cache (shared by all users) ---------------------------
    def cache_get(self, query: str) -> dict | None:
        row = self._one("select row_json from nutrition_cache where query = ?", (query,))
        return json.loads(row[0]) if row else None

    def cache_put(self, query: str, row: dict) -> None:
        with self._tx() as c:
            c.execute(
                "insert or replace into nutrition_cache(query, row_json) values (?, ?)",
                (query, json.dumps(row)),
            )
