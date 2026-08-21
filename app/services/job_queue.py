from app.core.redis_client import JOB_QUEUE, redis_client


def enqueue_job(job_id: str) -> None:
    redis_client.rpush(
        JOB_QUEUE,
        job_id,
    )
