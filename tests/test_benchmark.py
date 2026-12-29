import asyncio

from scripts.benchmark import benchmark, stats


def test_no_small_percentiles() -> None:
    assert "p95" not in stats([1.0] * 99)
    assert stats(list(map(float, range(100))))["p95"] == 94
    assert stats([], 1, 2) == dict(samples=0, errors=1, timeouts=2)


def test_offline() -> None:
    for row in asyncio.run(benchmark(False)).values():
        assert row["samples"] == 12 and row["errors"] == row["timeouts"] == 0
