import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import worker
from app.models.job import Job


@pytest.fixture
def sessions(monkeypatch):
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")
    schema = f"worker_test_{uuid4().hex}"
    admin = create_engine(url)
    with admin.begin() as db:
        db.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(url, connect_args={"options": f"-csearch_path={schema}"})
    try:
        Job.__table__.create(engine)
        factory = sessionmaker(bind=engine)
        monkeypatch.setattr(worker, "SessionLocal", factory)
        yield factory
    finally:
        engine.dispose()
        with admin.begin() as db:
            db.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


def add_job(sessions, **state):
    with sessions.begin() as db:
        job = Job(task_type="compute", payload={"n": 3}, **state)
        db.add(job)
        db.flush()
        return job.id


def test_two_workers_only_claim_one_attempt(sessions):
    job_id = add_job(sessions)
    start = Barrier(2, timeout=5)

    def run():
        start.wait()
        worker.process_job(job_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(run) for _ in range(2)]
        for call in calls:
            call.result(timeout=10)

    with sessions() as db:
        job = db.get(Job, job_id)
        assert (job.status, job.attempts, job.result["sum_of_squares"]) == ("completed", 1, 5)


def test_expired_attempt_is_recovered_and_active_attempt_is_left_alone(sessions):
    active_id = add_job(sessions, status="running", attempts=1, started_at=worker.utc_now())
    expired_id = add_job(
        sessions, status="running", attempts=1,
        started_at=worker.utc_now() - worker.RUN_TIMEOUT - timedelta(seconds=1),
    )
    assert worker.recover_interrupted_job()
    assert not worker.recover_interrupted_job()
    with sessions() as db:
        active = db.get(Job, active_id)
        recovered = db.get(Job, expired_id)
        assert (active.status, active.attempts) == ("running", 1)
        assert (recovered.status, recovered.attempts) == ("completed", 2)


def test_expired_final_attempt_fails(sessions):
    job_id = add_job(
        sessions, status="running", attempts=worker.MAX_ATTEMPTS,
        started_at=worker.utc_now() - worker.RUN_TIMEOUT - timedelta(seconds=1),
    )
    assert worker.recover_interrupted_job()
    with sessions() as db:
        job = db.get(Job, job_id)
        assert (job.status, job.attempts) == ("failed", worker.MAX_ATTEMPTS)
        assert job.completed_at is not None


def test_resumed_worker_cannot_overwrite_new_attempt(sessions, monkeypatch):
    job_id = add_job(sessions)

    def execute(task_type, payload, *, attempt):
        if attempt == 1:
            with sessions.begin() as db:
                job = db.get(Job, job_id)
                job.started_at = worker.utc_now() - worker.RUN_TIMEOUT - timedelta(seconds=1)
            assert worker.recover_interrupted_job()
        return {"finished_attempt": attempt}

    monkeypatch.setattr(worker, "execute_task", execute)
    worker.process_job(job_id)
    with sessions() as db:
        job = db.get(Job, job_id)
        assert (job.status, job.attempts, job.result["finished_attempt"]) == ("completed", 2, 2)
