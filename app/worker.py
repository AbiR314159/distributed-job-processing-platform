from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.core.redis_client import JOB_QUEUE, redis_client
from app.models.job import Job
from app.services.tasks import execute_task


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def process_job(job_id: str) -> None:

    with SessionLocal() as db:

        job = db.get(
            Job,
            job_id,
        )

        if job is None:
            print(
                f"[worker] Job {job_id} does not exist.",
                flush=True,
            )
            return

        if job.status != "queued":
            print(
                f"[worker] Skipping {job_id}: "
                f"status={job.status}",
                flush=True,
            )
            return

        job.status = "running"
        job.attempts += 1
        job.started_at = utc_now()
        job.error = None

        db.commit()

        print(
            f"[worker] Running "
            f"{job.id} ({job.task_type})",
            flush=True,
        )

        try:

            result = execute_task(
                job.task_type,
                job.payload,
            )

            job.status = "completed"
            job.result = result
            job.completed_at = utc_now()

            db.commit()

            print(
                f"[worker] Completed {job.id}",
                flush=True,
            )

        except Exception as exc:

            job.status = "failed"
            job.error = str(exc)
            job.completed_at = utc_now()

            db.commit()

            print(
                f"[worker] Failed "
                f"{job.id}: {exc}",
                flush=True,
            )


def run_worker() -> None:

    redis_client.ping()

    print(
        "[worker] Redis connected",
        flush=True,
    )

    print(
        f"[worker] Waiting on queue: "
        f"{JOB_QUEUE}",
        flush=True,
    )

    while True:

        item = redis_client.blpop(
            JOB_QUEUE,
            timeout=5,
        )

        if item is None:
            continue

        _, job_id = item

        process_job(job_id)


if __name__ == "__main__":
    run_worker()
