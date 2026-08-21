import pytest

from app.services.tasks import execute_task


def test_compute_task():
    result = execute_task(
        "compute",
        {"n": 10},
    )

    assert result == {
        "n": 10,
        "sum_of_squares": 285,
    }


def test_compute_rejects_negative_n():
    with pytest.raises(
        ValueError,
        match="non-negative",
    ):
        execute_task(
            "compute",
            {"n": -1},
        )


def test_compute_requires_integer():
    with pytest.raises(
        ValueError,
        match="integer",
    ):
        execute_task(
            "compute",
            {"n": "100"},
        )


def test_flaky_task_fails_before_recovery():
    with pytest.raises(
        RuntimeError,
        match="transient failure",
    ):
        execute_task(
            "flaky",
            {
                "fail_until_attempt": 2,
            },
            attempt=1,
        )


def test_flaky_task_recovers():
    result = execute_task(
        "flaky",
        {
            "fail_until_attempt": 2,
        },
        attempt=3,
    )

    assert result["recovered"] is True
    assert result["successful_attempt"] == 3


def test_unknown_task_fails():
    with pytest.raises(
        ValueError,
        match="Unsupported task type",
    ):
        execute_task(
            "unknown",
            {},
        )
