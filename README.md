# Distributed Job Processing Platform

A distributed background-job processing system built from scratch with **FastAPI, PostgreSQL, Redis, Python workers, and Docker Compose**.

Instead of wrapping Celery, this project implements the core queueing, worker competition, retry, idempotency, horizontal-scaling, and observability behavior directly.

## Highlights

- REST API for asynchronous job submission and status retrieval
- PostgreSQL-backed durable job state
- Redis producer/consumer queue
- Stateless worker processes that scale horizontally
- Delayed retries using a Redis sorted set
- Exponential backoff and max-attempt enforcement
- Database-enforced idempotency under concurrent requests
- Liveness, readiness, and metrics endpoints
- Docker Compose deployment with scalable workers
- pytest + GitHub Actions CI
- Reproducible 1-worker vs 3-worker benchmark

## Architecture

```mermaid
flowchart LR
    C[Client] -->|POST /jobs| A[FastAPI]
    A --> P[(PostgreSQL)]
    A -->|job ID| R[(Redis Queue)]

    R --> W1[Worker 1]
    R --> W2[Worker 2]
    R --> W3[Worker 3]

    W1 --> P
    W2 --> P
    W3 --> P

    W1 --> D[(Redis Retry ZSET)]
    W2 --> D
    W3 --> D

    D -->|due retries| R
    C -->|GET /jobs/{id}| A
```

## Job Lifecycle

```text
queued -> running -> completed
            |
            +-> retrying -> running
                    |
                    +-> failed after max attempts
```

Default retry delays are 1 second after attempt 1 and 2 seconds after attempt 2. Attempt 3 becomes a permanent failure.

## Horizontal Scaling Benchmark

Workload: **12 jobs × 0.5 seconds of simulated blocking work**.

| Configuration | Runtime | Throughput | Workers |
|---|---:|---:|---:|
| 1 worker | 6.320s | 1.90 jobs/s | 1 |
| 3 workers | 2.230s | 5.38 jobs/s | 3 |

**Measured speedup: 2.83×** from one worker to three workers.

Raw results are stored in `benchmark_results.json` and `benchmarks/`.

## Idempotent Submission

Clients can send an `Idempotency-Key` header. Concurrent requests using the same key and identical request body collapse to one PostgreSQL job and one Redis enqueue.

A PostgreSQL uniqueness constraint provides the final race-condition protection. Reusing the same key with a different request returns HTTP `409 Conflict`.

## API

Create a job:

```bash
curl -X POST http://localhost:8000/jobs \
  -H "Content-Type: application/json" \
  -H "Idempotency-Key: demo-job-1" \
  -d '{"task_type":"compute","payload":{"n":500000}}'
```

Read job state:

```text
GET /jobs/{job_id}
```

Operational endpoints:

```text
GET /health
GET /ready
GET /metrics
```

Interactive FastAPI docs are available at `http://localhost:8000/docs`.

## Quick Start

Requirements:

- Docker
- Docker Compose

Start the complete stack with three workers:

```bash
docker compose up -d --build --scale worker=3
```

Check readiness:

```bash
curl http://localhost:8000/ready
```

Run tests:

```bash
python -m pytest -q
```

Run the benchmark:

```bash
python scripts/benchmark.py --jobs 12 --seconds 0.5 --output benchmark_local.json
```

Stop the stack:

```bash
docker compose down -v
```

## Why PostgreSQL + Redis?

Redis handles fast queue coordination and retry scheduling. PostgreSQL is the durable source of truth for job status, attempts, payloads, results, errors, and timestamps.

Workers receive job IDs from Redis and load the authoritative job state from PostgreSQL before executing work.

## Engineering Decisions

**Custom worker implementation.** The queue and worker logic is implemented directly rather than delegated to Celery so the project exposes the underlying distributed-systems mechanics: producer/consumer queues, worker competition, retries, backoff, race conditions, and idempotency.

**Database-enforced idempotency.** Application-level checks alone can race under concurrent requests. PostgreSQL uniqueness provides the final concurrency guarantee.

**Non-blocking delayed retries.** Workers do not sleep while waiting for retries. Retry timestamps live in a Redis sorted set so workers remain available for other jobs.

**Horizontal scaling.** Workers are stateless consumers competing for Redis queue entries, so throughput can be increased by adding worker processes or containers without changing API code.

## Reliability Boundaries

Workers claim attempts with a conditional PostgreSQL update. Once a job is marked
running, another worker can recover it after 60 seconds, subject to the attempt
limit. A late worker's result is accepted only while it still owns the current
attempt. This timeout assumes tasks normally finish well within one minute.
Recovery can rerun a task, so tasks with external side effects need their own
idempotency safeguards.

Redis `BLPOP` still removes a queue entry before the database claim. A crash in
that gap can strand the job. PostgreSQL job creation and Redis enqueue are also
separate operations, as are retry-state persistence and retry scheduling.

Production-oriented extensions could include:

- Redis Streams or a visibility-timeout processing queue
- transactional outbox pattern
- dead-letter queue
- Alembic migrations
- task cancellation and execution timeouts
- Prometheus/OpenTelemetry metrics and tracing
- authentication and rate limiting
- Kubernetes deployment and autoscaling

## Tech Stack

Python 3.12 · FastAPI · PostgreSQL 16 · SQLAlchemy · Redis · Pydantic · pytest · Docker Compose · GitHub Actions
