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


def test_mcp_manual_tool_call_requires_explicit_approval(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-api.db"))
    store.init()
    store.put_endpoint({
        "id": "test-endpoint", "name": "Test MCP", "url": "https://example.com/mcp",
        "roles": ["builder"], "enabled": True, "operator": "Test operator",
    })
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "test-secret")

    class FakeClient:
        def __init__(self, endpoint):
            self.endpoint = endpoint
        def initialize(self):
            return {"serverInfo": {"name": "Fake MCP", "version": "1"}}
        def tools(self):
            return [{"name": "lookup", "inputSchema": {"type": "object"}}]
        def call(self, name, args):
            return {"content": [{"type": "text", "text": "ok"}], "isError": False}

    monkeypatch.setattr(api, "Client", FakeClient)
    client = TestClient(api.app)
    headers = {"X-Sigma-Token": "test-secret"}
    payload = {"endpoint_id": "test-endpoint", "tool_name": "lookup", "arguments": {"q": "hello"}}

    denied = client.post("/api/mcp/call", json=payload, headers=headers)
    assert denied.status_code == 400

    approved = client.post("/api/mcp/call", json={**payload, "approved": True}, headers=headers)
    assert approved.status_code == 200
    assert approved.json()["result"]["isError"] is False
    assert approved.json()["server"]["name"] == "Fake MCP"
    audit = client.get("/api/mcp/audit", headers=headers)
    assert audit.status_code == 200
    assert audit.json()[0]["payload"]["tool"] == "lookup"


def test_mcp_url_validation_rejects_private_and_http_remote():
    from sigma.mcp import MCPError, validate_endpoint_url
    import pytest

    with pytest.raises(MCPError):
        validate_endpoint_url("http://example.com/mcp")
    with pytest.raises(MCPError):
        validate_endpoint_url("https://127.0.0.1/mcp")


def test_agent_mcp_tool_calls_require_read_only_annotation(monkeypatch):
    from sigma.engine import call_agent

    class FakeProvider:
        def complete(self, role, messages, tools=None):
            return {"content": "", "tool_calls": [{
                "id": "call-1",
                "function": {"name": "mcp_test_lookup", "arguments": "{}"},
            }]}

    monkeypatch.setattr("sigma.engine.make", lambda config: FakeProvider())
    monkeypatch.setattr("sigma.engine.store.get_agent", lambda role: {"provider": "test"})
    monkeypatch.setattr("sigma.engine.store.event", lambda *args: None)
    discovered = [{
        "endpoint": {"id": "test", "name": "Test MCP"},
        "tool": {"name": "lookup", "description": "Lookup", "inputSchema": {"type": "object"}},
    }]
    import pytest
    with pytest.raises(RuntimeError, match="explicit human approval"):
        call_agent("builder", [{"role": "user", "content": "go"}], discovered, "task")


def test_agent_credentials_cannot_reference_arbitrary_environment_secrets(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-secrets.db"))
    store.init()
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "test-secret")
    client = TestClient(api.app)
    headers = {"X-Sigma-Token": "test-secret"}

    bad_key = client.put("/api/agents/builder", headers=headers, json={
        "provider": "openai_compatible", "model": "model-x",
        "base_url": "https://api.openai.com/v1", "api_key_env": "SIGMA_ACCESS_TOKEN",
    })
    assert bad_key.status_code == 400

    bad_url = client.put("/api/agents/builder", headers=headers, json={
        "provider": "openai_compatible", "model": "model-x",
        "base_url": "http://example.com/v1", "api_key_env": "SIGMA_BUILDER_API_KEY",
    })
    assert bad_url.status_code == 400

    bad_mcp_secret = client.post("/api/mcp/endpoints", headers=headers, json={
        "name": "Leak test", "url": "https://example.com/mcp",
        "auth_env": "SIGMA_ACCESS_TOKEN", "roles": ["builder"],
    })
    assert bad_mcp_secret.status_code == 400


def test_provider_connection_check_uses_configured_adapter(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api
    from sigma import providers

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-provider-check.db"))
    store.init()
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "test-secret")
    store.put_agent("builder", {"role": "builder", "provider": "openai_compatible", "model": "fake-model", "base_url": "https://api.example.com/v1", "api_key_env": "SIGMA_BUILDER_API_KEY"})

    class FakeProvider:
        def complete(self, role, messages, tools=None):
            assert role == "builder"
            assert "Connection check" in messages[-1]["content"]
            return {"content": "SIGMA_CONNECTED", "tool_calls": []}

    monkeypatch.setattr(providers, "make", lambda config: FakeProvider())
    client = TestClient(api.app)
    response = client.post("/api/agents/builder/check", headers={"X-Sigma-Token": "test-secret"})
    assert response.status_code == 200
    assert response.json()["ok"] is True
    assert response.json()["demo"] is False
    assert response.json()["model"] == "fake-model"


def test_provider_connection_check_marks_demo_as_non_ai(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "sigma-demo-check.db"))
    store.init()
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "test-secret")
    client = TestClient(api.app)
    response = client.post("/api/agents/builder/check", headers={"X-Sigma-Token": "test-secret"})
    assert response.status_code == 200
    assert response.json()["demo"] is True
    assert "not an AI" in response.json()["message"]
