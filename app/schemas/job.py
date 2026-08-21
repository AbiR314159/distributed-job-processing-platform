from datetime import datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)


class JobCreate(BaseModel):
    task_type: str

    payload: dict[str, Any] = Field(
        default_factory=dict,
    )


class JobRead(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
    )

    id: str
    idempotency_key: str | None

    task_type: str
    payload: dict[str, Any]

    status: str

    result: dict[str, Any] | None
    error: str | None

    attempts: int

    created_at: datetime
    started_at: datetime | None
    completed_at: datetime | None
