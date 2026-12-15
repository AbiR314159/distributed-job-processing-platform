import os
import socket
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update

from app.core.database import SessionLocal
from app.core.redis_client import JOB_QUEUE, redis_client
from app.models.job import Job
from app.services.job_queue import promote_due_retries, schedule_retry
from app.services.tasks import execute_task


WORKER_NAME = os.getenv("WORKER_NAME", f"{socket.gethostname()}-{os.getpid()}")
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "3"))
# The current tasks are bounded, including sleep (at most ten seconds).
RUN_TIMEOUT = timedelta(seconds=60)
RECOVERY_INTERVAL = 5


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def retry_delay(attempt: int) -> float:
    return float(2 ** (attempt - 1))


def process_job(job_id: str, *, expired_before: datetime | None = None) -> None:
    eligible = Job.status.in_(("queued", "retrying"))
    if expired_before is not None:
        eligible = (Job.status == "running") & (Job.started_at <= expired_before)

    with SessionLocal.begin() as db:
        claim = db.execute(
            update(Job)
            .where(Job.id == job_id, eligible, Job.attempts < MAX_ATTEMPTS)
            .values(
                status="running",
                attempts=Job.attempts + 1,
                started_at=func.now(),
                completed_at=None,
                error=None,
            )
            .returning(Job.task_type, Job.payload, Job.attempts)
        ).one_or_none()
        if claim is None and expired_before is not None:
            db.execute(
                update(Job)
                .where(Job.id == job_id, eligible, Job.attempts >= MAX_ATTEMPTS)
                .values(
                    status="failed",
                    error="Worker timed out on the final attempt",
                    completed_at=utc_now(),
                )
            )

    if claim is None:
        return

    task_type, payload, attempt = claim
    print(f"[{WORKER_NAME}] Running {job_id} ({task_type}) attempt={attempt}", flush=True)

    delay = None
    try:
        result = execute_task(task_type, payload, attempt=attempt)
    except Exception as exc:
        if attempt < MAX_ATTEMPTS:
            delay = retry_delay(attempt)
        values = {
            "status": "retrying" if delay is not None else "failed",
            "error": str(exc),
            "completed_at": None if delay is not None else utc_now(),
        }
    else:
        result["_worker"] = WORKER_NAME
        values = {
            "status": "completed",
            "result": result,
            "error": None,
            "completed_at": utc_now(),
        }

    with SessionLocal.begin() as db:
        # A worker that resumed after recovery cannot overwrite the newer attempt.
        saved = db.execute(
            update(Job)
            .where(Job.id == job_id, Job.status == "running", Job.attempts == attempt)
            .values(**values)
            .returning(Job.id)
        ).scalar_one_or_none()

    if saved is not None:
        if delay is not None:
            schedule_retry(job_id, delay)
        print(f"[{WORKER_NAME}] {job_id}: {values['status']} (attempt {attempt})", flush=True)


def recover_interrupted_job() -> bool:
    with SessionLocal() as db:
        # Compare database timestamps against the database clock.
        expired_before = db.scalar(select(func.now())) - RUN_TIMEOUT
        job_id = db.scalar(
            select(Job.id)
            .where(Job.status == "running", Job.started_at <= expired_before)
            .order_by(Job.started_at, Job.id)
            .limit(1)
        )
    if job_id is None:
        return False
    process_job(job_id, expired_before=expired_before)
    return True


def run_worker() -> None:
    redis_client.ping()
    print(f"[{WORKER_NAME}] Waiting on queue: {JOB_QUEUE}", flush=True)

    next_recovery = time.monotonic()
    while True:
        if time.monotonic() >= next_recovery:
            recover_interrupted_job()
            next_recovery = time.monotonic() + RECOVERY_INTERVAL

        promote_due_retries()
        item = redis_client.blpop(JOB_QUEUE, timeout=1)
        if item is not None:
            _, job_id = item
            process_job(job_id)


if __name__ == "__main__":
    run_worker()
