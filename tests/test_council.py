import json

import pytest

from sigma import store
from sigma import council


def _configure(monkeypatch, board="strategy"):
    for index, (seat_id, _, _) in enumerate(council.BOARDS[board]["seats"]):
        prefix = f"SIGMA_COUNCIL_{board.upper()}_{seat_id.upper()}"
        monkeypatch.setenv(prefix + "_MODEL", f"model-{index}")
        monkeypatch.setenv(prefix + "_API_KEY", f"test-key-{index}")


def test_configured_seats_requires_distinct_models(monkeypatch):
    _configure(monkeypatch)
    seats = council.configured_seats("strategy")
    assert len(seats) == 5
    assert len({seat["config"]["model"] for seat in seats}) == 5


def test_duplicate_model_configuration_is_rejected(monkeypatch):
    _configure(monkeypatch)
    monkeypatch.setenv("SIGMA_COUNCIL_STRATEGY_LOVELACE_MODEL", "model-0")
    with pytest.raises(RuntimeError, match="distinct"):
        council.configured_seats("strategy")


def test_missing_server_side_credentials_fail_before_session_creation(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council.db"))
    store.init()
    with pytest.raises(RuntimeError, match="not configured"):
        council.run_board_session("strategy", "Should we ship?")
    assert store.list_tasks() == []


def test_shadow_session_runs_independent_positions_and_one_challenge_round(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", str(tmp_path / "council.db"))
    store.init()
    _configure(monkeypatch)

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
            }
            return {"content": json.dumps(payload), "tool_calls": []}

    monkeypatch.setattr(council, "make", lambda config: FakeProvider(config))
    result = council.run_board_session("strategy", "Should we run a pilot?", "Context packet")

    assert result["status"] == "SHADOW_COMPLETE"
    assert result["member_count"] == 5
    assert len(result["first_passes"]) == 5
    assert len(result["challenge_round"]) == 5
    assert result["authority"] == "ADVISORY_ONLY"
    assert len(calls) == 11  # 5 independent + 5 challenges + chair synthesis
    record = store.get_task(result["task_id"])
    kinds = [event["kind"] for event in record["events"]]
    assert kinds.count("COUNCIL_POSITION") == 5
    assert kinds.count("COUNCIL_CHALLENGE") == 5
    assert kinds[-1] == "CLOSED"


def test_only_known_boards_are_accepted():
    with pytest.raises(ValueError, match="Unknown board"):
        council.configured_seats("resolution")
