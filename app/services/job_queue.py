import time

from app.core.redis_client import (
    JOB_QUEUE,
    RETRY_QUEUE,
    redis_client,
)


PROMOTE_RETRIES_SCRIPT = """
local jobs = redis.call(
    'ZRANGEBYSCORE',
    KEYS[1],
    '-inf',
    ARGV[1],
    'LIMIT',
    0,
    ARGV[2]
)

local moved = {}

for _, job_id in ipairs(jobs) do
    if redis.call('ZREM', KEYS[1], job_id) == 1 then
        redis.call('RPUSH', KEYS[2], job_id)
        table.insert(moved, job_id)
    end
end

return moved
"""


def enqueue_job(
    job_id: str,
) -> None:
    redis_client.rpush(
        JOB_QUEUE,
        job_id,
    )


def schedule_retry(
    job_id: str,
    delay_seconds: float,
) -> None:

    retry_at = (
        time.time()
        + delay_seconds
    )

    redis_client.zadd(
        RETRY_QUEUE,
        {
            job_id: retry_at,
        },
    )


def promote_due_retries(
    limit: int = 100,
) -> list[str]:

    now = time.time()

    moved = redis_client.eval(
        PROMOTE_RETRIES_SCRIPT,
        2,
        RETRY_QUEUE,
        JOB_QUEUE,
        now,
        limit,
    )

    return list(moved)
