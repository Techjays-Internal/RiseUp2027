import sqlite3
from datetime import UTC, date, datetime, timedelta

import pytest

from forkcast.store import LEGACY_USER, Store, UnknownUser

U = "asha"
OTHER = "sam"
DAY = date(2026, 12, 5)

LUNCH_ITEMS = [
    {"food": "chicken biryani", "grams": 300, "kcal_low": 540, "kcal_high": 740, "fdc_id": 123},
    {"food": "raita", "grams": 100, "kcal_low": 50, "kcal_high": 70, "fdc_id": None},
]
OATS = [{"food": "oats", "grams": 250, "kcal_low": 350, "kcal_high": 400, "fdc_id": None}]


def at(h, m=0, d=5):
    return datetime(2026, 12, d, h, m, tzinfo=UTC)


@pytest.fixture
def store():
    s = Store(":memory:")
    s.create_user(U, None)
    s.create_user(OTHER, None)
    yield s
    s.close()


# --- meals --------------------------------------------------------------


def test_add_meal_and_read_back(store):
    meal_id = store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    meals = store.meals_on(U, DAY)
    assert len(meals) == 1
    meal = meals[0]
    assert meal["id"] == meal_id
    assert meal["label"] == "lunch"
    assert meal["source"] == "live"
    assert [i["food"] for i in meal["items"]] == ["chicken biryani", "raita"]
    assert meal["kcal_low"] == 590
    assert meal["kcal_high"] == 810


def test_meals_belong_to_their_user(store):
    store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    store.add_meal(OTHER, at(8, 0), at(8, 0), "breakfast", "voice", OATS)
    assert [m["label"] for m in store.meals_on(U, DAY)] == ["lunch"]
    assert [m["label"] for m in store.meals_on(OTHER, DAY)] == ["breakfast"]
    assert store.meals_on("nobody", DAY) == []


def test_eaten_at_and_logged_at_are_separate(store):
    store.add_meal(U, at(12, 0), at(15, 0), "lunch", "voice", LUNCH_ITEMS)
    meal = store.meals_on(U, DAY)[0]
    assert datetime.fromisoformat(meal["eaten_at"]) == at(12, 0)
    assert datetime.fromisoformat(meal["logged_at"]) == at(15, 0)


def test_today_summary_sums_ranges_for_the_user_only(store):
    store.add_meal(U, at(8, 10), at(8, 10), "breakfast", "photo", OATS)
    store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    store.add_meal(U, at(19, 0, d=4), at(19, 0, d=4), "dinner", "live", OATS)
    store.add_meal(OTHER, at(9, 0), at(9, 0), "breakfast", "live", OATS)
    summary = store.today_summary(U, DAY)
    assert summary["date"] == "2026-12-05"
    assert len(summary["meals"]) == 2
    assert summary["kcal_low"] == 350 + 590
    assert summary["kcal_high"] == 400 + 810
    assert summary["water_ml"] == 0
    assert summary["water_goal_ml"] == 2000


def test_find_recent_duplicate(store):
    meal_id = store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    assert store.find_recent_duplicate(U, ["Raita", "Chicken Biryani"], since=at(12, 40)) == meal_id
    assert store.find_recent_duplicate(U, ["chicken biryani"], since=at(12, 40)) is None
    assert store.find_recent_duplicate(U, ["chicken biryani", "raita"], since=at(12, 42)) is None


def test_another_users_meal_is_not_a_duplicate(store):
    store.add_meal(OTHER, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    assert store.find_recent_duplicate(U, ["chicken biryani", "raita"], since=at(12, 40)) is None


def test_meals_on_uses_local_date_of_eaten_at(store):
    ist = datetime(2026, 12, 5, 0, 30).astimezone().tzinfo
    store.add_meal(
        U,
        datetime(2026, 12, 5, 0, 30, tzinfo=ist),
        at(1),
        "snack",
        "voice",
        [{"food": "milk", "grams": 200, "kcal_low": 110, "kcal_high": 130, "fdc_id": None}],
    )
    assert len(store.meals_on(U, DAY)) == 1


def test_add_meal_is_atomic(store):
    bad = [
        LUNCH_ITEMS[0],
        {"food": "raita", "grams": "a cup", "kcal_low": 50, "kcal_high": 70, "fdc_id": None},
    ]
    with pytest.raises(ValueError):
        store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", bad)
    assert store.meals_on(U, DAY) == []
    assert store.conn.execute("select count(*) from meal_items").fetchone()[0] == 0


def test_add_meal_stores_confidence(store):
    store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS, confidence="low")
    assert store.meals_on(U, DAY)[0]["confidence"] == "low"


def test_update_meal_replaces_items_and_totals(store):
    meal_id = store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS, confidence="low")
    brown = [{"food": "brown rice, cooked", "grams": 200, "kcal_low": 190, "kcal_high": 260, "fdc_id": 7}]
    assert store.update_meal(U, meal_id, brown, "high") is True
    meal = store.meals_on(U, DAY)[0]
    assert meal["id"] == meal_id
    assert [i["food"] for i in meal["items"]] == ["brown rice, cooked"]
    assert (meal["kcal_low"], meal["kcal_high"], meal["confidence"]) == (190, 260, "high")
    assert meal["label"] == "lunch"
    assert datetime.fromisoformat(meal["eaten_at"]) == at(12, 40)


def test_update_meal_of_another_user_changes_nothing(store):
    meal_id = store.add_meal(OTHER, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    assert store.update_meal(U, meal_id, OATS, "high") is False
    assert store.update_meal(U, 9999, OATS, "high") is False
    assert [i["food"] for i in store.meals_on(OTHER, DAY)[0]["items"]] == ["chicken biryani", "raita"]


def test_update_meal_is_atomic(store):
    meal_id = store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    bad = [OATS[0], {"food": "x", "grams": "lots", "kcal_low": 1, "kcal_high": 2, "fdc_id": None}]
    with pytest.raises(ValueError):
        store.update_meal(U, meal_id, bad, "high")
    meal = store.meals_on(U, DAY)[0]
    assert [i["food"] for i in meal["items"]] == ["chicken biryani", "raita"]
    assert meal["kcal_low"] == 590


# --- water --------------------------------------------------------------


def test_water_adds_up_per_user_and_day(store):
    first = store.add_water(U, at(9), 250)
    second = store.add_water(U, at(11), 500)
    store.add_water(U, at(23, d=4), 300)
    store.add_water(OTHER, at(10), 750)
    assert isinstance(first, int) and second != first
    assert store.today_summary(U, DAY)["water_ml"] == 750
    assert store.today_summary(OTHER, DAY)["water_ml"] == 750


@pytest.mark.parametrize("ml", [0, 49, 2001, -250])
def test_water_out_of_range_is_refused(store, ml):
    with pytest.raises(ValueError):
        store.add_water(U, at(9), ml)
    assert store.today_summary(U, DAY)["water_ml"] == 0


def test_water_goal_comes_from_the_profile(store):
    store.update_profile(U, water_goal_ml=2500)
    assert store.today_summary(U, DAY)["water_goal_ml"] == 2500


# --- profile ------------------------------------------------------------


def test_profile_defaults():
    with Store(":memory:") as s:
        assert s.get_profile(U) == {
            "name": None,
            "water_goal_ml": 2000,
            "wake_time": "07:00",
            "sleep_time": "23:00",
            "diet": None,
            "allergies": None,
        }


def test_update_profile_keeps_other_fields(store):
    store.update_profile(U, name="Asha", water_goal_ml=2500)
    profile = store.update_profile(U, allergies="peanuts")
    assert profile == {
        "name": "Asha",
        "water_goal_ml": 2500,
        "wake_time": "07:00",
        "sleep_time": "23:00",
        "diet": None,
        "allergies": "peanuts",
    }
    assert store.get_profile(U) == profile
    assert store.get_profile(OTHER)["name"] is None


def test_names_up_to_60_characters_are_kept_whole(store):
    assert store.update_profile(U, name="  " + "x" * 60 + " ")["name"] == "x" * 60


def test_update_profile_can_clear_a_text_field(store):
    store.update_profile(U, diet="vegetarian")
    assert store.update_profile(U, diet=None)["diet"] is None


@pytest.mark.parametrize(
    "fields",
    [
        {"shoe_size": 9},
        {"water_goal_ml": 100},
        {"water_goal_ml": 99999},
        {"wake_time": "7am"},
        {"sleep_time": "25:00"},
        {"name": "x" * 61},
        {"allergies": "y" * 201},
    ],
)
def test_update_profile_rejects_bad_fields(store, fields):
    before = store.get_profile(U)
    with pytest.raises(ValueError):
        store.update_profile(U, **fields)
    assert store.get_profile(U) == before


def test_known_users_are_users_with_a_profile(store):
    store.create_user("zoe", "Zoe")
    assert store.known_users() == [U, OTHER, "zoe"]
    assert store.get_profile(U)["water_goal_ml"] == 2000


def test_create_user_registers_the_user_with_a_name(store):
    profile = store.create_user("zoe", "  Zoe  ")
    assert profile == {
        "name": "Zoe",
        "water_goal_ml": 2000,
        "wake_time": "07:00",
        "sleep_time": "23:00",
        "diet": None,
        "allergies": None,
    }
    assert store.has_user("zoe")
    assert store.get_profile("zoe") == profile


def test_create_user_never_overwrites_an_existing_user(store):
    store.update_profile(U, name="Asha", allergies="peanuts")
    with pytest.raises(sqlite3.IntegrityError):
        store.create_user(U, "Someone else")
    assert store.get_profile(U)["name"] == "Asha"
    assert store.get_profile(U)["allergies"] == "peanuts"


def test_update_profile_never_creates_a_user(store):
    # Only create_user (POST /api/users) makes a user; a late tool call must not resurrect one.
    with pytest.raises(UnknownUser):
        store.update_profile("zoe", name="Zoe")
    with pytest.raises(UnknownUser):
        store.update_profile("zoe")
    assert not store.has_user("zoe")
    assert "zoe" not in store.known_users()


# --- memories -----------------------------------------------------------


def test_memories_newest_first_per_user(store):
    a = store.add_memory(U, "preference", "Takes chai with no sugar.", at(9))
    b = store.add_memory(U, "habit", "Skips breakfast on weekdays.", at(10))
    store.add_memory(OTHER, "fact", "Works night shifts.", at(11))
    assert store.memories(U) == [
        {"id": b, "kind": "habit", "text": "Skips breakfast on weekdays.", "created_at": at(10).isoformat()},
        {"id": a, "kind": "preference", "text": "Takes chai with no sugar.", "created_at": at(9).isoformat()},
    ]


def test_same_memory_twice_is_stored_once(store):
    first = store.add_memory(U, "preference", "Takes chai with no sugar.", at(9))
    again = store.add_memory(U, "preference", "  takes chai with no sugar. ", at(10))
    assert again == first
    assert len(store.memories(U)) == 1


@pytest.mark.parametrize(
    ("kind", "text"), [("diagnosis", "x"), ("fact", ""), ("fact", "   "), ("fact", "z" * 201)]
)
def test_bad_memories_are_refused(store, kind, text):
    with pytest.raises(ValueError):
        store.add_memory(U, kind, text, at(9))
    assert store.memories(U) == []


def test_delete_memory_only_for_its_user(store):
    mine = store.add_memory(U, "goal", "Wants more vegetables at dinner.", at(9))
    assert store.delete_memory(OTHER, mine) is False
    assert len(store.memories(U)) == 1
    assert store.delete_memory(U, mine) is True
    assert store.memories(U) == []
    assert store.delete_memory(U, mine) is False


# --- delete everything --------------------------------------------------


def test_writes_after_delete_are_refused(store):
    # A live session (or a nudge tick) that outlives "delete my data" must not write the
    # user back into the database.
    meal_id = store.add_meal(U, at(12), at(12), "lunch", "live", LUNCH_ITEMS)
    store.delete_user_data(U)

    with pytest.raises(UnknownUser):
        store.add_meal(U, at(13), at(13), "snack", "live", OATS)
    with pytest.raises(UnknownUser):
        store.update_meal(U, meal_id, OATS, "high")
    with pytest.raises(UnknownUser):
        store.add_water(U, at(13), 250)
    with pytest.raises(UnknownUser):
        store.add_memory(U, "fact", "Likes mangoes.", at(13))
    with pytest.raises(UnknownUser):
        store.update_profile(U, name="Asha")
    assert store.add_nudge(U, "water", "water:2026-12-05:14", "Glass?", ["log_water"], at(14)) is None

    for table in ("profile", "meals", "meal_items", "water_logs", "memories", "nudges"):
        rows = store.conn.execute(f"select 1 from {table} where user_id = ?", (U,)).fetchall()
        assert rows == [], table
    assert not store.has_user(U)


def test_writes_for_a_user_that_never_existed_are_refused(store):
    with pytest.raises(UnknownUser):
        store.add_water("nobody", at(9), 250)
    with pytest.raises(UnknownUser):
        store.add_meal("nobody", at(12), at(12), "lunch", "live", OATS)
    assert store.conn.execute("select count(*) from meals").fetchone()[0] == 0


def test_delete_user_data_removes_every_row_for_that_user_only(store):
    for user in (U, OTHER):
        store.update_profile(user, name=user)
        store.add_meal(user, at(12), at(12), "lunch", "live", LUNCH_ITEMS)
        store.add_water(user, at(13), 250)
        store.add_memory(user, "fact", "Likes mangoes.", at(9))
        store.add_nudge(user, "water", "water:2026-12-05:14", "Time for a glass?", ["log_water"], at(14))
    store.cache_put("raita", {"kcal_per_100g": 60})

    store.delete_user_data(U)

    for table in ("profile", "meals", "meal_items", "water_logs", "memories", "nudges"):
        rows = store.conn.execute(f"select user_id from {table}").fetchall()
        assert {r[0] for r in rows} == {OTHER}, table
    assert store.known_users() == [OTHER]
    assert store.cache_get("raita") == {"kcal_per_100g": 60}  # the nutrition cache is global


# --- nudges -------------------------------------------------------------


def test_add_nudge_dedupes_on_key_per_user(store):
    first = store.add_nudge(
        U, "water", "water:2026-12-05:14", "Time for a glass?", ["log_water", "not_now"], at(14)
    )
    assert isinstance(first, int)
    assert store.add_nudge(U, "water", "water:2026-12-05:14", "Again?", ["log_water"], at(14, 30)) is None
    assert isinstance(store.add_nudge(OTHER, "water", "water:2026-12-05:14", "Glass?", [], at(14)), int)


def test_pending_nudges_and_answering(store):
    n1 = store.add_nudge(U, "meal_gap", "meal_gap:2026-12-05", "Lunch time?", ["log_meal", "not_now"], at(13))
    n2 = store.add_nudge(U, "water", "water:2026-12-05:14", "A glass of water?", ["log_water"], at(14))
    assert store.pending_nudges(U, at(15)) == [
        {
            "id": n1,
            "kind": "meal_gap",
            "text": "Lunch time?",
            "actions": ["log_meal", "not_now"],
            "created_at": at(13).isoformat(),
        },
        {
            "id": n2,
            "kind": "water",
            "text": "A glass of water?",
            "actions": ["log_water"],
            "created_at": at(14).isoformat(),
        },
    ]
    assert store.answer_nudge(OTHER, n1, "not_now", at(15)) is False
    assert store.answer_nudge(U, n1, "not_now", at(15)) is True
    assert store.answer_nudge(U, n1, "log_meal", at(16)) is False  # already answered
    assert [n["id"] for n in store.pending_nudges(U, at(15))] == [n2]


def test_pending_nudges_expire_after_three_hours(store):
    # "Time for lunch?" is no use at dinner: only recent, unanswered nudges are pending.
    store.add_nudge(U, "water", "water:2026-12-05:09", "Glass?", ["log_water"], at(9, 59))
    edge = store.add_nudge(U, "water", "water:2026-12-05:10", "Glass?", ["log_water"], at(10))
    noon = store.add_nudge(U, "meal_gap", "meal_gap:2026-12-05", "Lunch?", ["dismiss"], at(12))
    assert [n["id"] for n in store.pending_nudges(U, at(13))] == [edge, noon]
    assert [n["id"] for n in store.pending_nudges(U, at(13), max_age=timedelta(hours=1))] == [noon]
    assert store.pending_nudges(U, at(15, 1)) == []


def test_nudge_snapshot(store):
    store.update_profile(U, water_goal_ml=2400, wake_time="06:30")
    store.add_meal(U, at(8), at(8), "breakfast", "live", OATS)
    store.add_meal(U, at(12, 40), at(12, 41), "lunch", "live", LUNCH_ITEMS)
    store.add_meal(U, at(20, d=4), at(20, d=4), "dinner", "live", OATS)
    store.add_water(U, at(9), 250)
    store.add_water(U, at(11, 15), 500)
    store.add_water(U, at(22, d=4), 300)
    store.add_nudge(U, "water", "water:2026-12-04:20", "Glass?", [], at(20, d=4))
    store.add_nudge(U, "meal_gap", "meal_gap:2026-12-05", "Lunch?", [], at(12))
    store.add_meal(OTHER, at(14), at(14), "lunch", "live", OATS)

    snap = store.nudge_snapshot(U, at(15))

    assert snap["profile"]["water_goal_ml"] == 2400
    assert snap["profile"]["wake_time"] == "06:30"
    assert snap["last_meal_at"] == at(12, 40)
    assert snap["meals_today"] == 2
    assert snap["water_ml_today"] == 750
    assert snap["last_water_at"] == at(11, 15)
    assert snap["nudges_today"] == [{"kind": "meal_gap", "key": "meal_gap:2026-12-05", "created_at": at(12)}]


def test_nudge_snapshot_for_a_new_user(store):
    snap = store.nudge_snapshot(U, at(15))
    assert snap["last_meal_at"] is None
    assert snap["last_water_at"] is None
    assert snap["meals_today"] == 0
    assert snap["water_ml_today"] == 0
    assert snap["nudges_today"] == []
    assert snap["profile"]["sleep_time"] == "23:00"


# --- nutrition cache ----------------------------------------------------


def test_cache_round_trip(store):
    assert store.cache_get("chicken biryani") is None
    row = {
        "fdc_id": 1,
        "matched_name": "Biryani, chicken",
        "kcal_per_100g": 180.0,
        "protein_g": 8.0,
        "carbs_g": 22.0,
        "fat_g": 6.5,
    }
    store.cache_put("chicken biryani", row)
    assert store.cache_get("chicken biryani") == row


# --- privacy ------------------------------------------------------------


def test_secure_delete_is_on(store):
    assert store.conn.execute("pragma secure_delete").fetchone()[0] == 1


def test_deleted_rows_do_not_linger_in_the_database_file(tmp_path):
    # Without secure_delete, "delete my data" leaves the text readable in free pages.
    path = tmp_path / "forkcast.db"
    with Store(str(path)) as s:
        s.create_user(U, "Asha")
        s.create_user(OTHER, "Sam")
        s.add_memory(OTHER, "fact", "Works night shifts.", at(9))
        s.add_memory(U, "fact", "Has a secret fondness for pickled herring.", at(9))
        s.delete_user_data(U)
    assert b"pickled herring" not in path.read_bytes()
    assert b"night shifts" in path.read_bytes()


# --- lifecycle ----------------------------------------------------------


def test_close_releases_the_connection():
    s = Store(":memory:")
    s.close()
    s.close()  # closing twice is harmless
    with pytest.raises(sqlite3.ProgrammingError):
        s.conn.execute("select 1")


# --- migration from the Week 1 schema -------------------------------------

WEEK1_SCHEMA = """
create table if not exists profile (
  id integer primary key check (id = 1),
  water_goal_glasses integer not null default 8,
  wake_time text not null default '07:00',
  sleep_time text not null default '22:00',
  fasting_window text,
  dietary_preferences text,
  allergies text
);
create table if not exists meals (
  id integer primary key,
  eaten_at text not null,
  logged_at text not null,
  source text not null,
  label text not null,
  kcal_low integer not null,
  kcal_high integer not null,
  confidence text
);
create table if not exists meal_items (
  id integer primary key,
  meal_id integer not null references meals(id) on delete cascade,
  food_name text not null,
  grams real not null,
  kcal_low integer not null,
  kcal_high integer not null,
  fdc_id integer
);
create table if not exists water_logs (
  id integer primary key,
  drank_at text not null,
  ml integer not null
);
create table if not exists symptoms (
  id integer primary key,
  meal_id integer references meals(id),
  reported_at text not null,
  text text not null,
  severity integer
);
create table if not exists nudges (
  id integer primary key,
  kind text not null,
  idempotency_key text not null unique,
  due_at text not null,
  sent_at text,
  text text,
  outcome text
);
create table if not exists nutrition_cache (
  query text primary key,
  row_json text not null
);
"""


@pytest.fixture
def week1_db(tmp_path):
    path = tmp_path / "forkcast.db"
    conn = sqlite3.connect(path)
    conn.executescript(WEEK1_SCHEMA)
    conn.execute(
        "insert into meals(eaten_at, logged_at, source, label, kcal_low, kcal_high, confidence) "
        "values (?, ?, 'live', 'lunch', 460, 620, 'high')",
        (at(12, 40).isoformat(), at(12, 41).isoformat()),
    )
    conn.execute(
        "insert into meal_items(meal_id, food_name, grams, kcal_low, kcal_high, fdc_id) "
        "values (1, 'chicken biryani', 300, 460, 620, 2709215)"
    )
    conn.execute("insert into water_logs(drank_at, ml) values (?, 500)", (at(10).isoformat(),))
    conn.execute(
        "insert into profile(id, water_goal_glasses, wake_time, sleep_time, dietary_preferences, allergies) "
        "values (1, 10, '06:00', '22:30', 'vegetarian', 'peanuts')"
    )
    conn.execute(
        "insert into nudges(kind, idempotency_key, due_at, text) "
        "values ('water', 'water:2026-12-05:14', ?, 'Glass?')",
        (at(14).isoformat(),),
    )
    conn.execute(
        "insert into nutrition_cache(query, row_json) values ('raita', ?)", ('{"kcal_per_100g": 60.0}',)
    )
    conn.commit()
    conn.close()
    return str(path)


def test_week1_database_is_migrated_to_demo_user(week1_db):
    U = LEGACY_USER
    with Store(week1_db) as s:
        meals = s.meals_on(U, DAY)
        assert [(m["label"], m["kcal_low"]) for m in meals] == [("lunch", 460)]
        assert meals[0]["items"][0]["fdc_id"] == 2709215
        assert s.today_summary(U, DAY)["water_ml"] == 500
        assert s.get_profile(U) == {
            "name": None,
            "water_goal_ml": 2500,
            "wake_time": "06:00",
            "sleep_time": "22:30",
            "diet": "vegetarian",
            "allergies": "peanuts",
        }
        # Nobody can reach demo-user through the API until the first user claims its rows,
        # so the scheduler must not nudge it.
        assert s.known_users() == []
        assert [n["text"] for n in s.pending_nudges(U, at(15))] == ["Glass?"]
        assert s.cache_get("raita") == {"kcal_per_100g": 60.0}
        # the new tables and per-user rules work on the migrated database
        assert s.add_nudge(U, "water", "water:2026-12-05:14", "Again?", [], at(15)) is None
        s.add_memory(U, "fact", "Likes mangoes.", at(9))
        assert len(s.meals_on(U, DAY)) == 1


def test_migration_is_idempotent(week1_db):
    U = LEGACY_USER
    with Store(week1_db) as s:
        s.add_memory(U, "fact", "Likes mangoes.", at(9))
    with Store(week1_db) as s:
        assert len(s.meals_on(U, DAY)) == 1
        assert s.today_summary(U, DAY)["water_ml"] == 500
        assert [m["text"] for m in s.memories(U)] == ["Likes mangoes."]
        assert len(s.pending_nudges(U, at(15))) == 1


LEGACY_TABLES = ("profile", "meals", "meal_items", "water_logs", "memories", "symptoms", "nudges")


def rows_of(s, user_id) -> dict[str, int]:
    return {
        t: s.conn.execute(f"select count(*) from {t} where user_id = ?", (user_id,)).fetchone()[0]
        for t in LEGACY_TABLES
    }


def test_the_first_user_of_an_upgraded_install_inherits_its_week1_log(week1_db):
    # demo-user is not a valid id, so nobody could reach these rows any more: the first
    # person to set up the upgraded (single-user) install gets them, settings included.
    with Store(week1_db) as s:
        s.add_memory(LEGACY_USER, "fact", "Likes mangoes.", at(9))
        s.conn.execute(
            "insert into symptoms(user_id, meal_id, reported_at, text) values (?, 1, ?, 'bloated')",
            (LEGACY_USER, at(14).isoformat()),
        )
        profile = s.create_user("u-first", "Asha")

        assert profile == {
            "name": "Asha",
            "water_goal_ml": 2500,
            "wake_time": "06:00",
            "sleep_time": "22:30",
            "diet": "vegetarian",
            "allergies": "peanuts",
        }
        assert set(rows_of(s, LEGACY_USER).values()) == {0}
        assert rows_of(s, "u-first") == {
            "profile": 1,
            "meals": 1,
            "meal_items": 1,
            "water_logs": 1,
            "memories": 1,
            "symptoms": 1,
            "nudges": 1,
        }
        meals = s.meals_on("u-first", DAY)
        assert meals[0]["items"][0]["food"] == "chicken biryani"
        assert s.today_summary("u-first", DAY)["water_ml"] == 500
        assert s.known_users() == ["u-first"]


def test_a_second_user_does_not_get_the_week1_log(week1_db):
    with Store(week1_db) as s:
        s.create_user("u-first", "Asha")
        s.create_user("u-second", "Sam")
        assert rows_of(s, "u-second") == {t: int(t == "profile") for t in LEGACY_TABLES}
        assert s.get_profile("u-second")["allergies"] is None
        assert len(s.meals_on("u-first", DAY)) == 1


def test_week1_rows_stay_put_when_the_install_already_has_users(week1_db):
    with Store(week1_db) as s:
        s.conn.execute("insert into profile(user_id, name) values ('u-earlier', 'Zoe')")
        s.create_user("u-new", "Sam")
        assert rows_of(s, "u-new") == {t: int(t == "profile") for t in LEGACY_TABLES}
        assert rows_of(s, LEGACY_USER)["meals"] == 1


def test_a_fresh_file_database_round_trips(tmp_path):
    path = str(tmp_path / "sub" / "forkcast.db")
    with Store(path) as s:
        s.create_user(U, "Asha")
        s.add_water(U, at(9), 250)
    with Store(path) as s:
        assert s.today_summary(U, DAY)["water_ml"] == 250


def test_has_user_is_true_only_for_registered_users():
    with Store(":memory:") as s:
        assert not s.has_user("u-000000000000000000000001")
        s.create_user("u-000000000000000000000001", "Asha")
        assert s.has_user("u-000000000000000000000001")
        s.delete_user_data("u-000000000000000000000001")
        assert not s.has_user("u-000000000000000000000001")
