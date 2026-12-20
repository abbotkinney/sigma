import json

import pytest

from sigma import store
from sigma import council


def _configure(monkeypatch, board="strategy"):
    prefix = f"SIGMA_COUNCIL_{board.upper()}"
    monkeypatch.setenv(prefix + "_MODEL", "shared-test-model")
    monkeypatch.setenv(prefix + "_API_KEY", "shared-test-key")


def test_configured_seats_accepts_one_shared_board_configuration(monkeypatch):
    _configure(monkeypatch)
    seats = council.configured_seats("strategy")
    assert len(seats) == 5
    assert {seat["config"]["model"] for seat in seats} == {"shared-test-model"}
    assert {seat["config"]["api_key_env"] for seat in seats} == {"SIGMA_COUNCIL_STRATEGY_API_KEY"}


def test_lweb_profile_reuses_harks_exact_five_role_contract(monkeypatch):
    expected = (
        "chair_product_direction",
        "systems_architect",
        "builder",
        "security_independent_audit",
        "operations_finance",
    )
    actual = tuple(seat[0] for seat in council.BOARDS["lweb"]["seats"])
    assert actual == expected
    _configure(monkeypatch, board="lweb")
    seats = council.configured_seats("lweb")
    assert len(seats) == 5
    assert tuple(seat["id"] for seat in seats) == expected

def test_seat_specific_configuration_can_override_shared_board_defaults(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setenv("SIGMA_COUNCIL_STRATEGY_LOVELACE_MODEL", "specialist-model")
    monkeypatch.setenv("SIGMA_COUNCIL_STRATEGY_LOVELACE_API_KEY", "specialist-key")
    seats = council.configured_seats("strategy")
    lovelace = next(seat for seat in seats if seat["id"] == "lovelace")
    jobs = next(seat for seat in seats if seat["id"] == "jobs")
    assert lovelace["config"]["model"] == "specialist-model"
    assert lovelace["config"]["api_key_env"] == "SIGMA_COUNCIL_STRATEGY_LOVELACE_API_KEY"
    assert jobs["config"]["model"] == "shared-test-model"


def test_missing_server_side_credentials_fail_before_session_creation(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council.db"))
    store.init()
    with pytest.raises(RuntimeError, match="not configured"):
        council.run_board_session("strategy", "Should we ship?", "Evidence packet", evidence_source="test://evidence")
    assert store.list_tasks() == []


def test_shadow_session_runs_independent_positions_and_one_challenge_round(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council.db"))
    store.init()
    _configure(monkeypatch, board="lweb")

    calls = []

    class FakeProvider:
        def __init__(self, config):
            self.config = config

        def complete(self, role, messages, tools=None):
            assert tools is None
            calls.append((self.config["model"], messages[-1]["content"]))
            payload = {
                "position": "A bounded pilot is preferable.",
                "recommendation": "REVISE",
                "evidence": ["No measured production evidence supplied."],
                "assumptions": ["The pilot can be isolated."],
                "risks": ["Scope may expand."],
                "strongest_counterargument": "Waiting may reduce risk.",
                "confidence": "LOW",
                "questions_for_challenge": ["What is the rollback?"],
                "decision_question": "Should we run a pilot?",
                "outcome": "REVISE",
                "independent_positions": [],
                "evidence_and_assumptions": [],
                "risks_and_failure_modes": [],
                "recommendation_and_alternatives": [],
                "confidence_and_unknowns": [],
                "success_measure": "A bounded pilot meets its acceptance criteria.",
                "dissent": [],
                "owner_decision_required": True,
            }
            return {"content": json.dumps(payload), "tool_calls": []}

    monkeypatch.setattr(council, "make", lambda config: FakeProvider(config))
    result = council.run_board_session("lweb", "Should we run a pilot?", "Context packet", evidence_source="test://pilot-context")

    assert result["status"] == "SHADOW_COMPLETE"
    assert result["member_count"] == 5
    assert len(result["first_passes"]) == 5
    assert len(result["challenge_round"]) == 5
    assert result["authority"] == "ADVISORY_ONLY"
    assert result["task_schema"] == "lweb.council.task/0.1"
    assert result["first_passes"][0]["provider"] == "openai_compatible"
    assert result["first_passes"][0]["model"] == "shared-test-model"
    assert result["challenge_round"][0]["provider"] == "openai_compatible"
    assert result["challenge_round"][0]["model"] == "shared-test-model"
    assert result["evidence"][0]["source"] == "test://pilot-context"
    assert result["evidence"][0]["integrity"] == "UNVERIFIED"
    assert {"decision_question", "outcome", "independent_positions", "evidence_and_assumptions",
            "risks_and_failure_modes", "recommendation_and_alternatives", "confidence_and_unknowns",
            "success_measure", "dissent", "owner_decision_required"}.issubset(result["advisory_memo"])
    assert len(calls) == 11  # 5 independent + 5 challenges + chair synthesis
    record = store.get_task(result["task_id"])
    kinds = [event["kind"] for event in record["events"]]
    assert kinds.count("COUNCIL_POSITION") == 5
    assert kinds.count("COUNCIL_CHALLENGE") == 5
    assert kinds[-1] == "CLOSED"


def test_only_known_boards_are_accepted():
    with pytest.raises(ValueError, match="Unknown board"):
        council.configured_seats("resolution")



def test_council_api_reports_unconfigured_seats_without_exposing_keys(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council-api-status.db"))
    store.init()
    monkeypatch.delenv("SIGMA_ACCESS_TOKEN", raising=False)
    response = TestClient(api.app).get("/api/council/boards")
    assert response.status_code == 200
    lweb = response.json()["lweb"]
    assert lweb["status"] == "NOT_CONFIGURED"
    assert lweb["required_seats"] == 5
    assert [seat["id"] for seat in lweb["seats"]] == [
        "chair_product_direction", "systems_architect", "builder",
        "security_independent_audit", "operations_finance",
    ]
    assert all("key" not in item for item in lweb["seats"])
    assert [seat["title"] for seat in lweb["seats"]] == [
        "Chair / Product Direction", "Systems Architect", "Builder",
        "Independent Security Audit", "Operations & Finance",
    ]
    assert all(seat["lens"] for seat in lweb["seats"])


def test_council_api_runs_a_shadow_session_with_mocked_distinct_members(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council-api-run.db"))
    store.init()
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "owner-secret")
    _configure(monkeypatch)

    class FakeProvider:
        def __init__(self, config):
            self.config = config

        def complete(self, role, messages, tools=None):
            payload = {
                "position": "Proceed with a reversible test.",
                "recommendation": "PROCEED",
                "evidence": ["Test fixture only."],
                "assumptions": ["A safe sandbox exists."],
                "risks": ["The fixture is not real model evidence."],
                "strongest_counterargument": "No real model has reviewed this.",
                "confidence": "LOW",
                "questions_for_challenge": ["What is the rollback?"],
                "decision_question": "Should we run a pilot?",
                "outcome": "REVISE",
                "independent_positions": [],
                "evidence_and_assumptions": [],
                "risks_and_failure_modes": [],
                "recommendation_and_alternatives": [],
                "confidence_and_unknowns": [],
                "success_measure": "A bounded pilot meets its acceptance criteria.",
                "dissent": [],
                "owner_decision_required": True,
            }
            return {"content": json.dumps(payload), "tool_calls": []}

    monkeypatch.setattr(council, "make", lambda config: FakeProvider(config))
    client = TestClient(api.app)
    headers = {"X-Sigma-Token": "owner-secret"}
    response = client.post("/api/council/sessions", headers=headers, json={
        "board": "strategy", "question": "Should we test the council runner?",
        "context": "Fixture evidence from tests.", "evidence_source": "test://council-fixture"
    })
    assert response.status_code == 202
    task_id = response.json()["task_id"]
    record = client.get(f"/api/council/sessions/{task_id}", headers=headers)
    assert record.status_code == 200
    assert record.json()["status"] == "COMPLETED"
    assert record.json()["result"]["status"] == "SHADOW_COMPLETE"
    assert record.json()["result"]["authority"] == "ADVISORY_ONLY"
    assert record.json()["contract"]["task_schema"] == "lweb.council.task/0.1"
    assert record.json()["contract"]["evidence"][0]["source"] == "test://council-fixture"


def test_council_panel_renders_provider_configuration_as_text():
    from pathlib import Path

    panel = Path("sigma/static/council.html").read_text(encoding="utf-8")
    assert ".innerHTML" not in panel
    assert "function refreshRunState()" in panel
    assert "evidenceSource" in panel
    assert "<title>Sigma · L-Web Five-Seat Council</title>" in panel
    assert "model.textContent = seat.model" in panel
    assert "state.textContent = seat.configured" in panel
    home = Path("sigma/static/index.html").read_text(encoding="utf-8")
    assert 'href="/static/council.html"' in home


def test_hark_task_contract_rejects_missing_or_duplicate_evidence():
    from advisory_board.core import validate_task_contract

    with pytest.raises(ValueError, match="at least one"):
        validate_task_contract("task-1", "Review this", [])
    evidence = [
        {"evidence_id": "same", "kind": "FACT", "source": "test://one"},
        {"evidence_id": "same", "kind": "CLAIM", "source": "test://two"},
    ]
    with pytest.raises(ValueError, match="duplicate evidence_id"):
        validate_task_contract("task-1", "Review this", evidence)
    with pytest.raises(ValueError, match="SHADOW"):
        validate_task_contract("task-1", "Review this", [evidence[0]], mode="LIVE")



def test_council_api_uses_existing_postgres_queue_when_configured(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sigma import api

    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council-pg-queue.db"))
    store.init()
    monkeypatch.setenv("SIGMA_ACCESS_TOKEN", "owner-secret")
    monkeypatch.setenv("SIGMA_DATABASE_URL", "postgresql://queue-test")
    _configure(monkeypatch, board="lweb")
    queued = []
    idempotency = {}

    def fake_enqueue(task_id, intent, contract, digest, idempotency_key=None):
        if idempotency_key and idempotency_key in idempotency:
            prior_digest, prior_task_id = idempotency[idempotency_key]
            if prior_digest != digest:
                return {"conflict": True}
            return {"task_id": prior_task_id, "status": "EXISTING"}
        queued.append((task_id, intent, contract, digest, idempotency_key))
        store.queue_local_task(task_id, intent, contract)
        if idempotency_key:
            idempotency[idempotency_key] = (digest, task_id)
        return {"task_id": task_id, "status": "QUEUED"}

    monkeypatch.setattr(store, "enqueue_task", fake_enqueue, raising=False)
    client = TestClient(api.app)
    response = client.post(
        "/api/council/sessions",
        headers={"X-Sigma-Token": "owner-secret", "Idempotency-Key": "council-request-1"},
        json={
            "board": "lweb",
            "question": "Should we run the queue-backed pilot?",
            "context": "Evidence packet for queue test.",
            "evidence_source": "test://queue-fixture",
        },
    )
    assert response.status_code == 202
    assert response.json()["status"] == "QUEUED"
    assert len(queued) == 1
    assert queued[0][4] == "council-request-1"
    assert queued[0][2]["kind"] == "ADVISORY_SHADOW_SESSION"
    assert store.get_task(queued[0][0])["status"] == "QUEUED"

    repeated = client.post(
        "/api/council/sessions",
        headers={"X-Sigma-Token": "owner-secret", "Idempotency-Key": "council-request-1"},
        json={
            "board": "lweb",
            "question": "Should we run the queue-backed pilot?",
            "context": "Evidence packet for queue test.",
            "evidence_source": "test://queue-fixture",
        },
    )
    assert repeated.status_code == 200
    assert repeated.json()["status"] == "EXISTING"
    assert repeated.json()["task_id"] == response.json()["task_id"]
    assert len(queued) == 1

    conflict = client.post(
        "/api/council/sessions",
        headers={"X-Sigma-Token": "owner-secret", "Idempotency-Key": "council-request-1"},
        json={
            "board": "lweb",
            "question": "A different question using the same key?",
            "context": "Evidence packet for queue test.",
            "evidence_source": "test://queue-fixture",
        },
    )
    assert conflict.status_code == 409
    assert len(queued) == 1



def test_sigma_worker_dispatches_queued_council_tasks(monkeypatch):
    from sigma import worker

    task_id = "queued-council-task"
    contract = {
        "kind": "ADVISORY_SHADOW_SESSION",
        "board": "lweb",
        "question": "Should the worker run this?",
        "evidence": [{
            "evidence_id": "evidence-1",
            "kind": "CLAIM",
            "source": "test://worker",
            "content": "Worker fixture evidence",
        }],
    }
    monkeypatch.setattr(store, "claim_task", lambda worker_id, lease_seconds: {
        "task_id": task_id,
        "intent": contract["question"],
        "contract": contract,
        "lease_token": "lease-token",
    }, raising=False)
    monkeypatch.setattr(store, "set_worker_lease", lambda task_id, token: None, raising=False)
    monkeypatch.setattr(store, "clear_worker_lease", lambda: None, raising=False)
    monkeypatch.setattr(store, "release_task", lambda task_id, token: None, raising=False)
    monkeypatch.setattr(worker, "_heartbeat", lambda task_id, token, stop, lost: None)
    calls = []
    monkeypatch.setattr(council, "execute_council_task", lambda tid, data: calls.append((tid, data)))

    assert worker.process_one() is True
    assert calls == [(task_id, contract)]
