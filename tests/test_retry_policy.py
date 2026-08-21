from app.worker import retry_delay


def test_exponential_backoff():
    assert retry_delay(1) == 1.0
    assert retry_delay(2) == 2.0
    assert retry_delay(3) == 4.0
    assert retry_delay(4) == 8.0
