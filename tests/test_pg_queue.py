import time
import os
import pytest

from sigma import store
from sigma import pg_store


@pytest.fixture(autouse=True)
def clean_database():
    if not os.getenv("SIGMA_DATABASE_URL"):
        pytest.skip("PostgreSQL integration test requires SIGMA_DATABASE_URL")
    store.init()
    with pg_store._conn() as db:
        db.execute("TRUNCATE sigma_outbox, sigma_events, sigma_idempotency, sigma_job_leases, sigma_tasks CASCADE")


def test_enqueue_is_atomic_and_idempotent():
    store.init()
    contract = {
        "intent": "Build a queue",
        "constraints": ["No extras"],
        "acceptance_criteria": ["Queued"],
        "policy": {"max_handoffs": 2, "max_rounds": 2},
    }
    first = pg_store.enqueue_task("task-a", "Build a queue", contract, "digest-a", "client-key-a")
    again = pg_store.enqueue_task("task-b", "Build a queue", contract, "digest-a", "client-key-a")
    assert first == {"task_id": "task-a", "status": "QUEUED"}
    assert again == {"task_id": "task-a", "status": "EXISTING"}
    conflict = pg_store.enqueue_task("task-c", "Different request", contract, "digest-b", "client-key-a")
    assert conflict["conflict"] is True
    record = pg_store.get_task("task-a")
    assert record["status"] == "QUEUED"
    assert [event["kind"] for event in record["events"]] == ["INTAKE"]


def test_claim_reclaim_and_stale_worker_fencing():
    store.init()
    contract = {
        "intent": "Lease task",
        "constraints": [],
        "acceptance_criteria": [],
        "policy": {"max_handoffs": 1, "max_rounds": 1},
    }
    pg_store.enqueue_task("lease-task", "Lease task", contract, "lease-digest")
    first = pg_store.claim_task("worker-one", lease_seconds=20)
    assert first and first["task_id"] == "lease-task"
    with pg_store._conn() as db:
        db.execute(
            "UPDATE sigma_job_leases SET lease_until=now()-interval '1 second' WHERE task_id=%s",
            ("lease-task",),
        )
    second = pg_store.claim_task("worker-two", lease_seconds=20)
    assert second and second["lease_token"] != first["lease_token"]
    pg_store.set_worker_lease("lease-task", first["lease_token"])
    with pytest.raises(RuntimeError, match="stale worker write rejected"):
        pg_store.event("lease-task", "STALE_WRITE", {})
    pg_store.clear_worker_lease()
    assert pg_store.heartbeat_task("lease-task", second["lease_token"], 20) is True
    pg_store.set_worker_lease("lease-task", second["lease_token"])
    pg_store.event("lease-task", "CURRENT_WORKER", {})
    pg_store.clear_worker_lease()
    assert any(e["kind"] == "CURRENT_WORKER" for e in pg_store.get_task("lease-task")["events"])


def test_independent_worker_executes_queued_task():
    from sigma.worker import process_one

    store.init()
    contract = {
        "intent": "Create a short welcome message",
        "constraints": [],
        "acceptance_criteria": [],
        "policy": {"max_handoffs": 2, "max_rounds": 2,
                   "human_approval_required_for_external_side_effects": True},
    }
    pg_store.enqueue_task("worker-run-task", "Create a short welcome message",
                          contract, "worker-run-digest")
    assert process_one() is True
    record = pg_store.get_task("worker-run-task")
    assert record["status"] == "COMPLETED"
    assert record["events"][-1]["kind"] == "CLOSED"
