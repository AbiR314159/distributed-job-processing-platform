# Distributed Job Processing Platform

A distributed background-job system built from scratch with **FastAPI, PostgreSQL, Redis, Python workers, and Docker Compose**.

Instead of wrapping Celery, this project directly implements queueing, worker competition, retries, exponential backoff, idempotency, horizontal scaling, and operational health checks.

## Highlights

- Async job submission and status API

- PostgreSQL durable job state

- Redis producer/consumer queue

- Multiple stateless worker processes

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

## Job lifecycle

```text

queued -> running -> completed

            |

            +-> retrying -> running

                    |

                    +-> failed after max attempts

```

Default retry delays are 1 second after attempt 1 and 2 seconds after attempt 2. Attempt 3 becomes a permanent failure.

## Horizontal scaling benchmark

Workload: **12 jobs × 0.5 seconds of simulated blocking work**.

| Configuration | Runtime | Throughput | Workers |

|---|---:|---:|---:|

| 1 worker | 6.320s | 1.90 jobs/s | 1 |

| 3 workers | 2.230s | 5.38 jobs/s | 3 |

**Measured speedup: 2.83×** from one worker to three workers.

Raw results are stored in `benchmark_results.json` and `benchmarks/`.

## Idempotency

Clients can send an `Idempotency-Key` header. Concurrent requests using the same key and identical request body collapse to one PostgreSQL job and one Redis enqueue. PostgreSQL uniqueness protects the final race condition. Reusing the key with a different request returns HTTP `409 Conflict`.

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

Interactive docs are at `http://localhost:8000/docs`.

## Quick start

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

Stop everything:

```bash

docker compose down -v

```

## Why PostgreSQL + Redis?

Redis provies fast queue coordination and retry scheduling. PostgreSQL stores truthfully and reliably in terms of statuses, job attempts, payloads, results, errors, and timestamps. Workers only get references to Redis keys, and they retrieve all important data from PostgreSQL.

## Reliability boundaries

The project intentionally documents where its guarantees stop. Queue consumption currently uses Redis `BLPOP`, so a worker crash after removing a job but before finishing the database update can leave that in-flight job without automatic recovery. PostgreSQL job creation and Redis enqueue are also separate operations rather than one atomic transaction.

You could implement production-related features like Redis Streams, a visibility-timeout processing queue, a transactional outbox, dead-letter queues, Alembic migrations, task cancellation/timeouts, Prometheus/OpenTelemetry, authentication/rate limiting, and Kubernetes autoscaling.

## Tech stack

Python 3.12 · FastAPI · PostgreSQL 16 · SQLAlchemy · Redis · Pydantic · pytest · Docker Compose · GitHub Actions
