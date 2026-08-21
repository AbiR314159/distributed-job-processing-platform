import os
import socket
from datetime import datetime, timezone

from app.core.database import SessionLocal
from app.core.redis_client import (
    JOB_QUEUE,
    redis_client,
)
from app.models.job import Job
from app.services.job_queue import (
    promote_due_retries,
    schedule_retry,
)
from app.services.tasks import execute_task


WORKER_NAME = os.getenv(
    "WORKER_NAME",
    f"{socket.gethostname()}-{os.getpid()}",
)

MAX_ATTEMPTS = int(
    os.getenv(
        "MAX_ATTEMPTS",
        "3",
    )
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def retry_delay(
    attempt: int,
) -> float:

    return float(
        2 ** (attempt - 1)
    )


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


        if job.status not in {
            "queued",
            "retrying",
        }:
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
        job.completed_at = None
        job.error = None

        db.commit()

        current_attempt = job.attempts


        print(
            f"[{WORKER_NAME}] "
            f"Running {job.id} "
            f"({job.task_type}) "
            f"attempt={current_attempt}",
            flush=True,
        )


        try:

            result = execute_task(
                job.task_type,
                job.payload,
                attempt=current_attempt,
            )

            result["_worker"] = (
                WORKER_NAME
            )

            job.status = "completed"
            job.result = result
            job.error = None
            job.completed_at = utc_now()

            db.commit()

            print(
                f"[{WORKER_NAME}] "
                f"Completed {job.id} "
                f"after {current_attempt} "
                f"attempt(s)",
                flush=True,
            )


        except Exception as exc:

            job.error = str(exc)

            if current_attempt < MAX_ATTEMPTS:

                delay = retry_delay(
                    current_attempt
                )

                job.status = "retrying"
                job.completed_at = None

                db.commit()

                schedule_retry(
                    job.id,
                    delay,
                )

                print(
                    f"[{WORKER_NAME}] "
                    f"Retrying {job.id} "
                    f"in {delay:.0f}s "
                    f"after error: {exc}",
                    flush=True,
                )

            else:

                job.status = "failed"
                job.completed_at = utc_now()

                db.commit()

                print(
                    f"[{WORKER_NAME}] "
                    f"Failed {job.id} "
                    f"permanently after "
                    f"{current_attempt} "
                    f"attempts: {exc}",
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
        f"Waiting on queue: "
        f"{JOB_QUEUE}",
        flush=True,
    )


    while True:

        promoted = (
            promote_due_retries()
        )

        if promoted:
            print(
                f"[{WORKER_NAME}] "
                f"Promoted retries: "
                f"{promoted}",
                flush=True,
            )


        item = redis_client.blpop(
            JOB_QUEUE,
            timeout=1,
        )

        if item is None:
            continue

        _, job_id = item

        process_job(
            job_id,
        )


if __name__ == "__main__":
    run_worker()
