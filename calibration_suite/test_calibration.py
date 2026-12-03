"""Known-workload cases for the fixture energy profiler contract."""
import time

import pytest


def burn(seconds: float) -> None:
    end = time.perf_counter() + seconds
    value = 0
    while time.perf_counter() < end:
        value += 1


@pytest.mark.parametrize(
    "module_res", ["alpha", "alpha", "beta"],
    indirect=True, scope="module", ids=["alpha-1", "alpha-2", "beta"],
)
def test_a1(session_res, module_res, func_res):
    """Three known body intervals, with two module fixture parameter values."""
    assert session_res == "session"
    assert module_res in {"alpha", "beta"}
    assert func_res == "function"
    burn(0.3)


@pytest.mark.parametrize("module_res", ["beta"], indirect=True, scope="module")
def test_a2(session_res, module_res, func_res, addfin):
    assert session_res == "session"
    assert module_res == "beta"
    assert func_res == "function"
    assert addfin == "addfin"


def test_b2(session_res, cheap):
    assert session_res == "session"
    assert cheap == 1


@pytest.mark.skip(reason="calibration of skipped test outcomes")
def test_b_skip(session_res):
    raise AssertionError("a skipped calibration test must not run")


def test_b_fail():
    pytest.fail("calibration of a test-body failure")


def test_g_error(broken):
    """The fixture setup raises before this body can run."""
    raise AssertionError("the broken fixture should prevent test execution")
