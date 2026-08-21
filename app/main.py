from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import func, select, text

from app.api.jobs import router as jobs_router
from app.core.database import (
    Base,
    SessionLocal,
    engine,
)
from app.core.redis_client import (
    JOB_QUEUE,
    RETRY_QUEUE,
    redis_client,
)
from app.models.job import Job


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(
        bind=engine,
    )

    yield


app = FastAPI(
    title="Distributed Job Processing Platform",
    version="0.7.0",
    lifespan=lifespan,
)


app.include_router(
    jobs_router
)


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
    }


@app.get("/ready")
def readiness() -> dict[str, str]:
    try:
        with engine.connect() as connection:
            connection.execute(
                text("SELECT 1")
            )

        redis_client.ping()

    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Dependency unavailable: {exc}",
        ) from exc

    return {
        "status": "ready",
        "postgres": "ok",
        "redis": "ok",
    }


@app.get("/metrics")
def metrics() -> dict[str, object]:
    with SessionLocal() as db:
        rows = db.execute(
            select(
                Job.status,
                func.count(Job.id),
            ).group_by(
                Job.status
            )
        ).all()

    jobs_by_status = {
        status: count
        for status, count in rows
    }

    return {
        "jobs_by_status": jobs_by_status,
        "queue_depth": redis_client.llen(
            JOB_QUEUE
        ),
        "retry_queue_depth": redis_client.zcard(
            RETRY_QUEUE
        ),
    }
