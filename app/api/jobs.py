from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import Job
from app.schemas.job import JobCreate, JobRead
from app.services.job_queue import enqueue_job


router = APIRouter(
    prefix="/jobs",
    tags=["jobs"],
)


@router.post(
    "",
    response_model=JobRead,
    status_code=status.HTTP_201_CREATED,
)
def create_job(
    request: JobCreate,
    db: Session = Depends(get_db),
) -> Job:

    job = Job(
        task_type=request.task_type,
        payload=request.payload,
    )

    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        enqueue_job(job.id)

    except Exception as exc:

        job.status = "enqueue_failed"
        job.error = str(exc)

        db.commit()
        db.refresh(job)

        raise HTTPException(
            status_code=503,
            detail="Job was stored but could not be queued",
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
