"""Independent PostgreSQL queue worker for Sigma.

Run with: python -m sigma.worker
Each process claims work through PostgreSQL leases; task state remains shared.
"""
import os
import signal
import threading
import time
import uuid

from . import store
from .engine import run

POLL_SECONDS = max(1, int(os.getenv("SIGMA_WORKER_POLL_SECONDS", "2")))
LEASE_SECONDS = max(20, int(os.getenv("SIGMA_WORKER_LEASE_SECONDS", "60")))
WORKER_ID = os.getenv("SIGMA_WORKER_ID") or ("worker-" + str(uuid.uuid4()))


def _heartbeat(task_id, token, stop, lost):
    interval = max(5, LEASE_SECONDS // 3)
    while not stop.wait(interval):
        try:
            if not store.heartbeat_task(task_id, token, LEASE_SECONDS):
                lost.set()
                return
        except Exception:
            lost.set()
            return


def process_one():
    job = store.claim_task(WORKER_ID, LEASE_SECONDS)
    if not job:
        return False
    task_id, token = job["task_id"], job["lease_token"]
    stop = threading.Event()
    lost = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat, args=(task_id, token, stop, lost), daemon=True
    )
    store.set_worker_lease(task_id, token)
    heartbeat.start()
    try:
        if job["contract"].get("kind") == "ADVISORY_SHADOW_SESSION":
            from .council import execute_council_task
            execute_council_task(task_id, job["contract"])
        else:
            run(job["intent"], task_id=task_id, contract_data=job["contract"])
    except Exception:
        # A lost lease deliberately prevents this worker from overwriting the
        # current owner's state. The next lease holder will recover the task.
        if not lost.is_set():
            raise
    finally:
        stop.set()
        heartbeat.join(timeout=2)
        store.clear_worker_lease()
        store.release_task(task_id, token)
    return True


def main():
    if not os.getenv("SIGMA_DATABASE_URL"):
        raise RuntimeError("SIGMA_DATABASE_URL is required; SQLite is single-process only")
    store.init()
    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    while not stopping.is_set():
        try:
            worked = process_one()
        except Exception as exc:
            print("Sigma worker error: " + str(exc), flush=True)
            worked = False
        if not worked:
            stopping.wait(POLL_SECONDS)


if __name__ == "__main__":
    main()
