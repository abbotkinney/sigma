from sigma.engine import contract, run
from sigma import store

def test_contract_clamps_server_limits():
    c=contract("Build a site",["No extras"],["It runs"],99,99)
    assert c["intent"]=="Build a site"
    assert c["policy"]["max_handoffs"]<=4
    assert c["policy"]["max_rounds"]<=3

def test_contract_defaults():
    c=contract("Create a report",[],[],4,3)
    assert c["constraints"] and c["acceptance_criteria"]
    assert c["policy"]["human_approval_required_for_external_side_effects"] is True

def test_test_agents_complete_a_bounded_task(tmp_path, monkeypatch):
    monkeypatch.setattr(store,"DB_PATH",str(tmp_path / "sigma-test.db"))
    store.init()
    result=run("Create a short welcome message",[],[],4,3)
    assert result["status"]=="COMPLETED"
    assert result["closure"]=="ACCEPTED"
    assert result["handoffs"]==0
    record=store.get_task(result["task_id"])
    assert record["status"]=="COMPLETED"
    assert [e["kind"] for e in record["events"]][-1]=="CLOSED"


def test_public_mcp_starter_set_is_preloaded_and_removable(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-catalog.db"))
    store.init()
    endpoints = store.endpoints()
    assert {x["id"] for x in endpoints} >= {
        "builtin-context7", "builtin-deepwiki", "builtin-ms-learn"
    }
    assert all(x["status"] == "Not checked" for x in endpoints)
    assert all(x["operator"] for x in endpoints)
    assert store.delete_endpoint("builtin-context7") is True
    assert "builtin-context7" not in {x["id"] for x in store.endpoints()}


def test_endpoint_discovery_metadata_is_persisted(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-discovery.db"))
    store.init()
    result = store.update_endpoint_check(
        "builtin-context7",
        "Connected",
        {"name": "Context7 MCP", "version": "1.2.3"},
        [{"name": "search_docs", "description": "Search library docs"}],
    )
    assert result["status"] == "Connected"
    assert result["server_name"] == "Context7 MCP"
    assert result["server_version"] == "1.2.3"
    assert result["tools"][0]["name"] == "search_docs"
