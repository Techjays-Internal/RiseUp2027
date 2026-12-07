import json
import subprocess
import sys

from support_resolver.store.db import connect
from support_resolver.store.generate import generate_fixtures
from support_resolver.store.seed import BASE_DB, FIXTURES, build_db, main


def _fixtures() -> dict:
    return json.loads(FIXTURES.read_text())


def test_fixture_file_is_in_repo_data_folder():
    assert FIXTURES.parts[-3:] == ("data", "fixtures", "store.json")
    assert BASE_DB.parts[-2:] == ("data", "store.db")
    assert FIXTURES.exists()


def test_fixture_contents():
    fx = _fixtures()
    assert len(fx["customers"]) == 30
    assert len(fx["orders"]) == 100
    order_ids = {o["id"] for o in fx["orders"]}
    assert order_ids == {i["order_id"] for i in fx["order_items"]}
    for o in fx["orders"]:
        items = [i for i in fx["order_items"] if i["order_id"] == o["id"]]
        assert round(sum(i["price"] * i["qty"] for i in items), 2) == round(o["total"], 2)
    assert all(c["email"].endswith("@example.com") for c in fx["customers"])


def test_build_db_loads_fixtures_exactly(tmp_path):
    fx = _fixtures()
    conn = connect(build_db(tmp_path / "s.db"))
    orders = [dict(r) for r in conn.execute("SELECT * FROM orders ORDER BY id")]
    customers = [dict(r) for r in conn.execute("SELECT * FROM customers ORDER BY id")]
    conn.close()
    assert all(o.pop("delivery_note") is None for o in orders)  # fixture orders carry no note
    assert orders == sorted(fx["orders"], key=lambda o: o["id"])
    assert customers == sorted(fx["customers"], key=lambda c: c["id"])


def test_generator_reproduces_committed_fixtures(tmp_path):
    out = generate_fixtures(tmp_path / "store.json")
    assert json.loads(out.read_text()) == _fixtures()


def test_build_db_works_without_faker(tmp_path):
    code = (
        "import sys; sys.modules['faker'] = None\n"
        "from support_resolver.store.seed import build_db\n"
        f"build_db(r'{tmp_path / 'nf.db'}')\n"
    )
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_db_command_builds_base_db(tmp_path):
    out = tmp_path / "store.db"
    main(["--out", str(out)])
    conn = connect(out)
    assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 100
    conn.close()
