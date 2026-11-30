from tests.test_grc import COMPANY, f, result
from verity.storage import store


def test_save_and_list_history(tmp_path):
    db = tmp_path / "v.db"
    store.save(COMPANY, result([f("no_mfa", "high")]), "report", db=db)
    rows = store.history(db)
    assert len(rows) == 1 and rows[0]["rating"] == "High" and rows[0]["domain"] == "acme.test"
    assert '"no_mfa"' in rows[0]["findings"]
