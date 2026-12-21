import pytest
from gpu_lab import verify, worker


def test_two_halves_are_bound_to_session_and_position() -> None:
    run = "a" * 32
    first, second = (worker(run, half, True) for half in (0, 1))
    verify(run, [first, second], True)
    for reports in (
        [first],
        [second, first],
        [first, first],
        [first, second | {"run": "b" * 32}],
    ):
        with pytest.raises(ValueError):
            verify(run, reports, True)
    with pytest.raises(ValueError):
        verify(run, [first, second], False)
    second["hashes"][1] = first["hashes"][1]
    with pytest.raises(ValueError):
        verify(run, [first, second], True)


def test_cuda_report_requires_bounded_numeric_measurements() -> None:
    run = "b" * 32
    metrics = {"ms": 10, "watts": 20, "joules": 25}
    reports = [
        worker(run, half, True) | {"mode": "cuda", "metrics": metrics}
        for half in (0, 1)
    ]
    verify(run, reports, False)
    for value in (True, float("nan"), 76, -1):
        reports[1]["metrics"] = metrics | {"watts": value}
        with pytest.raises(ValueError):
            verify(run, reports, False)
