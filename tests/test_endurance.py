"""Exercise the adaptive stop condition without waiting for browser cycles."""

import pytest

from tests.endurance_qa import LIMITS, MAXIMUM, checkpoint, run


def history(count, **trends):
    return [
        {k: trends[k](n) if k in trends else 0 for k in LIMITS}
        for n in range(1, count + 1)
    ]


def test_complete_rotations_ignore_warmup_and_an_isolated_spike():
    stable = [5.71, 6.13, 6.42, 6.51, 6.85, 6.91, 6.97]
    samples = history(14, heapMiB=lambda n: stable[n - 1] if n <= 7 else 7 + (n == 12))
    for n in range(1, 7):
        assert checkpoint(samples[:n], "short") is None
    assert checkpoint(samples[:7], "short") == {}
    for n in range(1, 14):
        assert checkpoint(samples[:n], "targeted") is None
    assert checkpoint(samples, "targeted") == {}


def test_growth_can_level_off_in_the_next_rotation():
    samples = history(14, listeners=lambda n: min(n, 7))
    assert checkpoint(samples[:7], "short") == {"listeners": 4}
    assert checkpoint(samples, "short") == {}


def test_gradual_heap_leak_fails_even_below_the_absolute_limit():
    samples = history(MAXIMUM, heapMiB=lambda n: 7 + n * 0.15)
    assert checkpoint(samples[:7], "short") == {"heapMiB": 0.15}
    assert checkpoint(samples[:14], "targeted") == {"heapMiB": 0.15}
    assert samples[-1]["heapMiB"] - samples[1]["heapMiB"] < LIMITS["heapMiB"]
    with pytest.raises(AssertionError, match="did not settle"):
        checkpoint(samples, "targeted")


@pytest.mark.parametrize("resource,limit", LIMITS.items())
def test_previous_growth_limits_still_apply_after_a_plateau(resource, limit):
    rows = history(14, **{resource: lambda n: limit + 1 if n > 7 else 0})
    with pytest.raises(AssertionError, match=resource):
        checkpoint(rows, "targeted")


@pytest.mark.parametrize("params", [(1800, 7, 3), (0, 22, 1), (0, 7, 3)])
def test_actions_never_starts_a_long_run(monkeypatch, params):
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(ValueError, match="local only"):
        run(*params)
