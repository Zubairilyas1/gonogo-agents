"""Trend classification on synthetic monthly series (the plan's "done when")."""

from datetime import date

import pytest

from src.trends import MonthStat, classify, last_months, monthly_series

AS_OF = date(2026, 12, 2)


def series(launches: list[int]) -> list[MonthStat]:
    months = last_months(AS_OF, len(launches))
    return [MonthStat(m, n, n) for m, n in zip(months, launches, strict=True)]


@pytest.mark.parametrize(
    ("launches", "label"),
    [
        ([1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 7, 8], "rising"),  # more every month
        ([9, 9, 8, 8, 7, 6, 5, 4, 3, 3, 2, 1], "saturated"),  # many launches, falling
        ([2, 1, 1, 1, 1, 0, 1, 0, 0, 1, 0, 0], "flat"),  # falling, but too few to be saturated
        ([4, 4, 5, 4, 4, 4, 5, 4, 4, 4, 5, 4], "flat"),  # steady
        ([0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1], "flat"),  # fewer than MIN_CARDS launches
        ([0] * 12, "flat"),
    ],
)
def test_trend_labels(launches: list[int], label: str) -> None:
    assert classify(series(launches)).label == label


def test_slope_is_relative_so_size_does_not_matter() -> None:
    small = classify(series([1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 7, 8]))
    big = classify(series([10 * n for n in [1, 1, 2, 2, 3, 3, 4, 5, 5, 6, 7, 8]]))
    assert small.slope == pytest.approx(big.slope, abs=1e-3)
    assert small.slope > 0.05


def test_last_months_cross_the_year() -> None:
    months = last_months(date(2026, 2, 15), 4)
    assert months == [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]


def test_monthly_series_counts_launches_and_mentions_in_the_window() -> None:
    cards = [
        (date(2026, 12, 1), 3),
        (date(2026, 12, 20), 1),
        (date(2026, 1, 5), 2),
        (date(2024, 6, 1), 9),  # outside the window
        (None, 5),  # no date
    ]
    stats = monthly_series(cards, AS_OF)
    assert len(stats) == 12 and stats[-1].month == date(2026, 12, 1)
    assert (stats[-1].launches, stats[-1].mentions) == (2, 4)
    assert (stats[0].month, stats[0].launches, stats[0].mentions) == (date(2026, 1, 1), 1, 2)
    assert sum(s.launches for s in stats) == 3
