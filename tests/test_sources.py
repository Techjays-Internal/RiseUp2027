"""The source layer on the real demo data: discovery, read-only queries, saving results and joining
across sources."""

import pytest

from autobi.sources import ToolError, Workspace


def test_workspace_lists_each_source_with_its_kind_and_objects(workspace):
    listed = {s["name"]: s for s in workspace.list_sources()}

    assert listed["billing"]["kind"] == "sql" and listed["crm"]["kind"] == "files"
    assert sorted(listed["billing"]["objects"]) == ["invoices", "plans", "subscriptions"]
    assert sorted(listed["crm"]["objects"]) == ["accounts", "support_tickets"]


def test_list_objects_gives_row_counts(workspace):
    objects = {o["name"]: o["rows"] for o in workspace.list_objects("billing")}
    assert objects["plans"] == 3


def test_describe_sql_object_shows_columns_keys_and_sample(workspace):
    info = workspace.describe("billing", "subscriptions")

    names = [c["name"] for c in info["columns"]]
    assert names[:3] == ["id", "customer_ref", "plan_id"]
    assert {"column": "plan_id", "references": "plans.id"} in info["foreign_keys"]
    assert info["rows"] == 160 and len(info["sample"]) == 3


def test_describe_file_object_shows_columns_and_sample(workspace):
    info = workspace.describe("crm", "accounts")

    assert "account_id" in [c["name"] for c in info["columns"]]
    assert info["rows"] == 180 and info["sample"][0]["account_id"].startswith("ACC-")


def test_query_caps_rows_and_says_it_truncated(workspace):
    result = workspace.run_query("billing", "SELECT id FROM invoices", save_as=None)
    assert len(result["rows"]) == 50 and result["truncated"] is True


@pytest.mark.parametrize("sql", [
    "DELETE FROM plans",
    "WITH x AS (SELECT 1) DELETE FROM plans",
    "SELECT 1; DROP TABLE plans",
])
def test_sql_source_refuses_writes(workspace, sql):
    with pytest.raises(ToolError):
        workspace.run_query("billing", sql, save_as=None)
    assert workspace.run_query("billing", "SELECT COUNT(*) FROM plans", save_as=None)["rows"] == [[3]]


@pytest.mark.parametrize("sql", [
    "DELETE FROM crm.accounts",
    "SELECT * FROM read_csv('/etc/hostname')",
    "COPY crm.accounts TO '/tmp/autobi-leak.csv'",
])
def test_duckdb_refuses_writes_and_outside_files(workspace, sql):
    with pytest.raises(ToolError):
        workspace.run_query("crm", sql, save_as=None)


def test_saved_result_joins_with_a_file_source(workspace):
    workspace.run_query("billing", "SELECT customer_ref, seats FROM subscriptions", save_as="subs")
    result = workspace.run_query(
        "crm",
        "SELECT COUNT(*) FROM scratch.subs s JOIN crm.accounts a ON a.account_id = s.customer_ref",
        save_as=None,
    )
    assert result["rows"] == [[160]]


def test_unknown_source_error_names_the_real_ones(workspace):
    with pytest.raises(ToolError, match="billing"):
        workspace.run_query("warehouse", "SELECT 1", save_as=None)


def test_oracle_holds_every_object_of_every_source(workspace):
    con = workspace.oracle()
    assert con.execute("SELECT COUNT(*) FROM billing.plans").fetchone()[0] == 3
    assert con.execute("SELECT COUNT(*) FROM crm.support_tickets").fetchone()[0] == 420


def test_config_loads_sources_and_notes(tmp_path, demo_dir):
    config = tmp_path / "sources.toml"
    config.write_text(
        f'[workspace]\nnotes = "Revenue means paid invoices."\nprofile = "{tmp_path}/profile.md"\n\n'
        f'[[source]]\nname = "billing"\nkind = "sql"\nurl = "sqlite:///{demo_dir}/billing.db"\n'
    )
    ws = Workspace.from_config(config)
    assert ws.notes == "Revenue means paid invoices." and [s["name"] for s in ws.list_sources()] == ["billing"]
