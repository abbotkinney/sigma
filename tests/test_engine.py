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
