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

    raise ValueError(
        f"Unsupported task type: {task_type}"
    )
