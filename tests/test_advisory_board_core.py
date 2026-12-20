import json

import pytest

from advisory_board.core import run_session


def _members():
    return [
        {"id": f"seat-{i}", "title": f"Seat {i}", "lens": "Evidence and risk lens", "model": f"model-{i}"}
        for i in range(5)
    ]


def _evidence():
    return [{"evidence_id": "ev-1", "kind": "CLAIM", "source": "test://fixture", "content": "Evidence packet"}]


def _response(include_memo=False):
    result = {
        "position": "A bounded pilot is preferable.",
        "recommendation": "REVISE",
        "evidence": ["No measured production evidence supplied."],
        "assumptions": ["The pilot can be isolated."],
        "risks": ["Scope may expand."],
        "strongest_counterargument": "Waiting may reduce risk.",
        "confidence": "LOW",
        "questions_for_challenge": ["What is the rollback?"],
    }
    if include_memo:
        result.update({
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
        })
    return json.dumps(result)


def test_core_runs_without_sigma_host_dependencies():
    calls = []
    events = []

    def complete(member, messages):
        calls.append(member["id"])
        is_memo = "required_sections" in messages[-1]["content"]
        return _response(include_memo=is_memo)

    result = run_session(
        board_key="strategy",
        board_title="Strategy Board",
        members=_members(),
        question="Should we run a pilot?",
        context="Evidence packet",
        task_id="task-1",
        complete=complete,
        emit=lambda kind, payload: events.append((kind, payload)),
        evidence=_evidence(),
    )

    assert result["status"] == "SHADOW_COMPLETE"
    assert result["authority"] == "ADVISORY_ONLY"
    assert len(result["first_passes"]) == 5
    assert len(result["challenge_round"]) == 5
    assert len(calls) == 11
    assert [kind for kind, _ in events].count("COUNCIL_POSITION") == 5
    assert [kind for kind, _ in events].count("COUNCIL_CHALLENGE") == 5


def test_core_rejects_chair_memo_missing_required_sections():
    def complete(member, messages):
        return _response(include_memo=False)

    with pytest.raises(RuntimeError, match="missing required fields"):
        run_session(
            board_key="strategy",
            board_title="Strategy Board",
            members=_members(),
            question="Should we run a pilot?",
            context="",
            task_id="task-2",
            complete=complete,
            emit=lambda kind, payload: None,
            evidence=_evidence(),
        )


def test_core_rejects_wrong_typed_member_fields():
    bad = json.loads(_response())
    bad["evidence"] = "not-a-list"
    with pytest.raises(RuntimeError, match="invalid field type: evidence"):
        from advisory_board.core import parse_response
        parse_response(json.dumps(bad))


def test_core_rejects_invalid_chair_outcome():
    bad = json.loads(_response(include_memo=True))
    bad["outcome"] = "APPROVED"
    with pytest.raises(RuntimeError, match="invalid outcome"):
        from advisory_board.core import parse_response, MEMO_FIELDS
        parse_response(json.dumps(bad), required_extra=MEMO_FIELDS)
