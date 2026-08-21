from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    status,
)
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import Job
from app.schemas.job import (
    JobCreate,
    JobRead,
)
from app.services.job_queue import enqueue_job


router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
)


def get_job_by_idempotency_key(
    db: Session,
    key: str,
) -> Job | None:

    return db.scalar(
        select(Job).where(
            Job.idempotency_key == key
        )
    )


def same_request(
    job: Job,
    request: JobCreate,
) -> bool:

    return (
        job.task_type == request.task_type
        and job.payload == request.payload
    )


def validate_existing_request(
    job: Job,
    request: JobCreate,
) -> Job:

    if not same_request(
        job,
        request,
    ):
        raise HTTPException(
            status_code=409,
            detail=(
                "Idempotency key was already "
                "used with a different request"
            ),
        )

    return job


@router.post(
    "",
    response_model=JobRead,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    request: JobCreate,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(
        default=None,
        alias="Idempotency-Key",
    ),
) -> Job:

    if idempotency_key is not None:

        idempotency_key = (
            idempotency_key.strip()
        )

        if not idempotency_key:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Idempotency-Key "
                    "cannot be empty"
                ),
            )

        if len(idempotency_key) > 255:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Idempotency-Key must "
                    "be at most 255 characters"
                ),
            )


        existing = (
            get_job_by_idempotency_key(
                db,
                idempotency_key,
            )
        )

        if existing is not None:

            return validate_existing_request(
                existing,
                request,
            )


    job = Job(
        idempotency_key=idempotency_key,
        task_type=request.task_type,
        payload=request.payload,
    )

    db.add(job)


    try:

        db.commit()


    except IntegrityError:

        db.rollback()

        if idempotency_key is None:
            raise


        existing = (
            get_job_by_idempotency_key(
                db,
                idempotency_key,
            )
        )


        if existing is None:

            raise HTTPException(
                status_code=409,
                detail=(
                    "Could not claim "
                    "idempotency key"
                ),
            )


        return validate_existing_request(
            existing,
            request,
        )


    db.refresh(job)


    try:

        enqueue_job(
            job.id,
        )


    except Exception as exc:

        job.status = "enqueue_failed"
        job.error = str(exc)

        db.commit()
        db.refresh(job)

        raise HTTPException(
            status_code=503,
            detail=(
                "Job was stored but "
                "could not be queued"
            ),
        )


    return job


@router.get(
    "/{job_id}",
    response_model=JobRead,
)
def get_job(
    job_id: str,
    db: Session = Depends(get_db),
) -> Job:

    job = db.get(
        Job,
        job_id,
    )

    if job is None:

        raise HTTPException(
            status_code=404,
            detail="Job not found",
        )

    return job
