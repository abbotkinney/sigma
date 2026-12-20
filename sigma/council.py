"""Sigma host integration for the host-independent advisory-board runner."""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone

from advisory_board.core import run_session
from . import store
from .providers import make

BOARDS = {
    "lweb": {
        "title": "L-Web Five-Seat Council",
        "seats": [
            ("chair_product_direction", "Chair / Product Direction", "Keep the decision question, user value and scope clear. Synthesize the advice without erasing disagreement or claiming authority."),
            ("systems_architect", "Systems Architect", "Examine system boundaries, interfaces, compatibility and architecture. Distinguish existing implementation from proposals and assumptions."),
            ("builder", "Builder", "Identify the smallest practical, reversible implementation path. Reuse working implementations and distinguish tested behavior from unverified claims."),
            ("security_independent_audit", "Independent Security Audit", "Challenge trust boundaries, permissions, data exposure, failure modes and unsafe assumptions. Do not present an advisory review as security certification."),
            ("operations_finance", "Operations & Finance", "Examine operational burden, maintainability, dependencies, cost, resource limits and measurable delivery outcomes."),
        ],
    },
    "strategy": {
        "title": "Strategy & Governance Board",
        "seats": [
            ("jobs", "Chair / Product Vision & Focus", "Focus on the user problem, product coherence, prioritization and simplicity. Guard against taste being mistaken for evidence."),
            ("lovelace", "Systems Imagination & Future Architecture", "Explore formal structures and long-range possibilities. Separate implemented facts from hypotheses and propose falsifiable experiments."),
            ("feynman", "Skeptical Evidence & First Principles", "Challenge unsupported claims, demand reproducible evidence and propose tests that could prove the idea wrong."),
            ("drucker", "Organization, Outcomes & Accountability", "Require an accountable owner, measurable outcome, time horizon and review point. Prefer value over activity."),
            ("munger", "Risk, Incentives & Inversion", "Run a pre-mortem, examine incentives and second-order effects, quantify downside where possible and suggest reversible tests."),
        ],
    },
    "engineering": {
        "title": "Engineering & Delivery Board",
        "seats": [
            ("torvalds", "Chief Systems Architect", "Inspect real interfaces and compatibility. Preserve separate implementations and demand evidence from exact files, commits and tests."),
            ("wozniak", "Builder & Prototyper", "Find the smallest reversible working prototype. Preserve existing code and distinguish tested behavior from assumptions."),
            ("hopper", "Protocols, Debugging & Interoperability", "Specify schemas, state machines, errors, versioning and conformance tests. Never silently change a wire format."),
            ("hamilton", "Safety, Reliability & Verification", "Define acceptance, failure states, rollback, recovery and verification. Treat untested behavior as unknown."),
            ("shannon", "Communications, Information & Protocol Efficiency", "Analyze framing, information loss, integrity, bandwidth, retries, ordering and latency. Separate protocol facts from hypotheses."),
        ],
    },
}


def _slug(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", value.upper()).strip("_")


def _member_config(board: str, seat_id: str) -> dict:
    prefix = f"SIGMA_COUNCIL_{_slug(board)}_{_slug(seat_id)}"
    model = os.getenv(prefix + "_MODEL", "").strip()
    key_env = prefix + "_API_KEY"
    key = os.getenv(key_env)
    base_url = os.getenv(prefix + "_BASE_URL", "https://api.openai.com/v1").strip()
    if not model or not key:
        raise RuntimeError(
            f"Seat {board}/{seat_id} is not configured; set {prefix}_MODEL and the server-side {key_env}."
        )
    return {
        "provider": "openai_compatible",
        "model": model,
        "base_url": base_url,
        "api_key_env": key_env,
    }


def configured_seats(board: str) -> list[dict]:
    if board not in BOARDS:
        raise ValueError("Unknown board")
    configs = []
    fingerprints = set()
    for seat_id, title, lens in BOARDS[board]["seats"]:
        cfg = _member_config(board, seat_id)
        fingerprint = (cfg["provider"], cfg["model"], cfg["base_url"])
        if fingerprint in fingerprints:
            raise RuntimeError(
                "Every seat must use a distinct provider/model/base URL configuration for an independent shadow session."
            )
        fingerprints.add(fingerprint)
        configs.append({"id": seat_id, "title": title, "lens": lens, "config": cfg})
    return configs


def run_board_session(board: str, question: str, context: str = "", task_id: str | None = None, *, evidence_source: str, evidence_kind: str = "CLAIM") -> dict:
    """Run a bounded five-seat session using configured models and Sigma event storage."""
    if board not in BOARDS:
        raise ValueError("Unknown board")
    if not isinstance(question, str) or not question.strip() or len(question) > 12000:
        raise ValueError("Question must be 1-12000 characters")
    if len(context) > 30000:
        raise ValueError("Context exceeds 30000 characters")

    if not isinstance(context, str) or not context.strip():
        raise ValueError("A non-empty evidence packet is required for a Council session")
    if not isinstance(evidence_source, str) or not evidence_source.strip():
        raise ValueError("Evidence source is required")
    evidence = [{"evidence_id": "evidence-1", "kind": evidence_kind, "source": evidence_source.strip(), "revision": "UNKNOWN", "integrity": "UNVERIFIED", "content": context.strip()}]
    configured = configured_seats(board)
    tid = task_id or str(uuid.uuid4())
    contract = {
        "kind": "ADVISORY_SHADOW_SESSION",
        "board": board,
        "question": question,
        "context": context,
        "seats": [
            {"id": member["id"], "title": member["title"], "model": member["config"]["model"]}
            for member in configured
        ],
        "rounds": 2,
        "task_schema": "lweb.council.task/0.1",
        "mode": "SHADOW",
        "side_effects": False,
        "requested_output": "ADVISORY_MEMO",
        "decision_class": "ADVISORY",
        "max_challenge_rounds": 1,
        "evidence": evidence,
        "authority": "ADVISORY_ONLY",
        "human_ratification_required": True,
        "tools_enabled": False,
    }
    if task_id is None:
        store.save_task(tid, question, contract)
    else:
        store.update_task(tid, "RUNNING", None)
    store.event(tid, "COUNCIL_INTAKE", {
        "board": board, "question": question, "seat_count": len(configured)
    })

    members = [
        {
            "id": member["id"],
            "title": member["title"],
            "lens": member["lens"],
            "provider": member["config"]["provider"],
            "model": member["config"]["model"],
            "config": member["config"],
        }
        for member in configured
    ]

    def complete(member: dict, messages: list[dict]) -> str:
        response = make(member["config"]).complete("council_member", messages)
        return response.get("content") or ""

    result = run_session(
        board_key=board,
        board_title=BOARDS[board]["title"],
        members=members,
        question=question,
        context=context,
        task_id=tid,
        complete=complete,
        emit=lambda kind, payload: store.event(tid, kind, payload),
        evidence=evidence,
    )
    result["completed_at"] = datetime.now(timezone.utc).isoformat()
    store.update_task(tid, "COMPLETED", result)
    store.event(tid, "COUNCIL_MEMO", {
        "memo": result["advisory_memo"], "authority": "ADVISORY_ONLY"
    })
    store.event(tid, "CLOSED", {
        "status": "SHADOW_COMPLETE", "human_ratification_required": True
    })
    return result


def execute_council_task(task_id: str, contract: dict) -> None:
    """Execute a persisted Council task from either the local runner or queue worker."""
    try:
        evidence = contract.get("evidence") or []
        if len(evidence) != 1:
            raise ValueError("Council task requires exactly one evidence packet")
        item = evidence[0]
        run_board_session(
            contract["board"],
            contract["question"],
            item.get("content", ""),
            task_id=task_id,
            evidence_source=item.get("source", ""),
            evidence_kind=item.get("kind", "CLAIM"),
        )
    except Exception as exc:
        result = {"status": "BLOCKED", "reason": str(exc)[:500], "authority": "ADVISORY_ONLY"}
        store.update_task(task_id, "BLOCKED", result)
        store.event(task_id, "CLOSED", result)
