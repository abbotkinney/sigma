"""Authenticated HTTP routes for advisory-board shadow sessions."""
import os
import uuid

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel, Field

from . import store
from .council import BOARDS, configured_seats, run_board_session

router = APIRouter(prefix="/api/council", tags=["council"])


class CouncilSessionRequest(BaseModel):
    board: str = Field(pattern="^(lweb|strategy|engineering)$")
    question: str = Field(min_length=3, max_length=12000)
    context: str = Field(min_length=1, max_length=30000)
    evidence_source: str = Field(min_length=1, max_length=1000)


def _seat_status(board: str, seat_id: str, title: str, lens: str) -> dict:
    prefix = f"SIGMA_COUNCIL_{board.upper()}_{seat_id.upper()}"
    model = os.getenv(prefix + "_MODEL", "").strip()
    key_configured = bool(os.getenv(prefix + "_API_KEY"))
    return {"id": seat_id, "title": title, "lens": lens, "model": model or None, "configured": bool(model and key_configured)}


def _execute_session(task_id: str, board: str, question: str, context: str, evidence_source: str):
    try:
        run_board_session(board, question, context, task_id=task_id, evidence_source=evidence_source)
    except Exception as exc:
        result = {"status": "BLOCKED", "reason": str(exc)[:500], "authority": "ADVISORY_ONLY"}
        store.update_task(task_id, "BLOCKED", result)
        store.event(task_id, "CLOSED", result)


@router.get("/boards")
def list_council_boards():
    result = {}
    for board, definition in BOARDS.items():
        seats = [_seat_status(board, seat_id, title, lens) for seat_id, title, lens in definition["seats"]]
        configured = all(x["configured"] for x in seats)
        distinct = len({(x["model"], os.getenv(f"SIGMA_COUNCIL_{board.upper()}_{x['id'].upper()}_BASE_URL", "https://api.openai.com/v1")) for x in seats}) == len(seats)
        result[board] = {
            "title": definition["title"],
            "status": "READY_FOR_SHADOW_SESSION" if configured and distinct else "NOT_CONFIGURED",
            "configured_seats": sum(1 for x in seats if x["configured"]),
            "required_seats": len(seats),
            "distinct_models": distinct,
            "seats": seats,
            "authority": "ADVISORY_ONLY",
        }
    return result


@router.post("/sessions", status_code=202)
def create_council_session(request: CouncilSessionRequest, background_tasks: BackgroundTasks):
    if not request.question.strip() or not request.context.strip() or not request.evidence_source.strip():
        raise HTTPException(422, "Question, evidence packet, and evidence source must be nonblank")
    try:
        members = configured_seats(request.board)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(409, str(exc)) from exc
    task_id = str(uuid.uuid4())
    contract = {
        "kind": "ADVISORY_SHADOW_SESSION",
        "board": request.board,
        "question": request.question,
        "task_schema": "lweb.council.task/0.1",
        "mode": "SHADOW",
        "side_effects": False,
        "requested_output": "ADVISORY_MEMO",
        "decision_class": "ADVISORY",
        "max_challenge_rounds": 1,
        "evidence": [{"evidence_id": "evidence-1", "kind": "CLAIM", "source": request.evidence_source, "revision": "UNKNOWN", "integrity": "UNVERIFIED", "content": request.context}],
        "authority": "ADVISORY_ONLY",
        "human_ratification_required": True,
        "tools_enabled": False,
        "seats": [{"id": m["id"], "title": m["title"], "model": m["config"]["model"]} for m in members],
    }
    store.save_task(task_id, request.question, contract)
    store.event(task_id, "COUNCIL_QUEUED", {"board": request.board, "seat_count": len(members)})
    background_tasks.add_task(_execute_session, task_id, request.board, request.question, request.context, request.evidence_source)
    return {"task_id": task_id, "status": "QUEUED", "board": request.board, "authority": "ADVISORY_ONLY"}


@router.get("/sessions/{task_id}")
def get_council_session(task_id: str):
    record = store.get_task(task_id)
    if not record or record.get("contract", {}).get("kind") != "ADVISORY_SHADOW_SESSION":
        raise HTTPException(404, "Council session not found")
    return record
