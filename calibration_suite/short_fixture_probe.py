"""Synthetic setup work for repeated cpu_load measurements."""

from time import thread_time_ns

import pytest


@pytest.fixture
def cpu_setup(request):
    duration_ms, operations = request.param
    for _ in range(operations):
        deadline = thread_time_ns() + duration_ms * 1_000_000
        while thread_time_ns() < deadline:
            pass


@pytest.mark.parametrize(
    "cpu_setup",
    [pytest.param((duration, count), id=f"{duration}ms-x{count}")
     for count in (1, 16) for duration in (0, 5, 20, 100, 500)],
    indirect=True,
)
def test_short_setup(cpu_setup):
    pass
