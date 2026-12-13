from sigma.engine import contract
def test_contract_clamps_server_limits():
    c=contract("Build a site",["No extras"],["It runs"],99,99)
    assert c["intent"]=="Build a site"
    assert c["policy"]["max_handoffs"]<=4
    assert c["policy"]["max_rounds"]<=3
def test_contract_defaults():
    c=contract("Create a report",[],[],4,3)
    assert c["constraints"] and c["acceptance_criteria"]
    assert c["policy"]["human_approval_required_for_external_side_effects"] is True
