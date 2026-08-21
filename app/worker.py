import os
import socket
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.core.redis_client import JOB_QUEUE, redis_client
from app.models.job import Job
from app.services.tasks import execute_task


WORKER_NAME = os.getenv(
    "WORKER_NAME",
    f"{socket.gethostname()}-{os.getpid()}",
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def process_job(
    job_id: str,
) -> None:

    with SessionLocal() as db:

        job = db.get(
            Job,
            job_id,
        )

        if job is None:
            print(
                f"[{WORKER_NAME}] "
                f"Job {job_id} does not exist.",
                flush=True,
            )
            return

        if job.status != "queued":
            print(
                f"[{WORKER_NAME}] "
                f"Skipping {job_id}: "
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
            f"[{WORKER_NAME}] "
            f"Running {job.id} "
            f"({job.task_type})",
            flush=True,
        )


        try:

            result = execute_task(
                job.task_type,
                job.payload,
            )

            result["_worker"] = WORKER_NAME

            job.status = "completed"
            job.result = result
            job.completed_at = utc_now()

            db.commit()

            print(
                f"[{WORKER_NAME}] "
                f"Completed {job.id}",
                flush=True,
            )


        except Exception as exc:

            job.status = "failed"
            job.error = str(exc)
            job.completed_at = utc_now()

            db.commit()

            print(
                f"[{WORKER_NAME}] "
                f"Failed {job.id}: {exc}",
                flush=True,
            )


def run_worker() -> None:

    redis_client.ping()

    print(
        f"[{WORKER_NAME}] Redis connected",
        flush=True,
    )

    print(
        f"[{WORKER_NAME}] "
        f"Waiting on queue: {JOB_QUEUE}",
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

        process_job(
            job_id,
        )


if __name__ == "__main__":
    run_worker()
