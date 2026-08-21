import time
from typing import Any


def execute_task(
    task_type: str,
    payload: dict[str, Any],
) -> dict[str, Any]:

    if task_type == "compute":

        n = payload.get("n")

        if not isinstance(n, int):
            raise ValueError(
                "compute task requires integer payload field 'n'"
            )

        if n < 0:
            raise ValueError(
                "n must be non-negative"
            )

        if n > 10_000_000:
            raise ValueError(
                "n is too large"
            )

        total = sum(
            i * i
            for i in range(n)
        )

        return {
            "n": n,
            "sum_of_squares": total,
        }


    if task_type == "sleep":

        seconds = payload.get(
            "seconds",
            1,
        )

        if not isinstance(
            seconds,
            (int, float),
        ):
            raise ValueError(
                "sleep task requires numeric 'seconds'"
            )

        if seconds < 0 or seconds > 10:
            raise ValueError(
                "seconds must be between 0 and 10"
            )

        time.sleep(seconds)

        return {
            "slept_seconds": seconds,
        }


    raise ValueError(
        f"Unsupported task type: {task_type}"
    )
