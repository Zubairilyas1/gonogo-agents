"""Monthly niche series and trend labels (pure functions).

For each niche, over the last WINDOW_MONTHS months (the current month included):
  launches  cards published in the month
  mentions  sources of those cards (listings and feedback: comments, issues)

Trend slope = least-squares slope of monthly launches divided by the mean, so +0.10 means
"about 10 % more launches every month" for a big or a small niche alike.

  rising     slope >= +RISING (5 % a month)
  saturated  slope <= -RISING and at least SATURATED_MIN launches in the window
             (many launches, falling growth)
  flat       everything else, and any niche with fewer than MIN_CARDS launches in the window
             (too little data to call a trend)
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

import numpy as np

WINDOW_MONTHS = 12
RISING = 0.05
SATURATED_MIN = 20
MIN_CARDS = 5


@dataclass(frozen=True)
class MonthStat:
    month: date  # first day of the month
    launches: int
    mentions: int


@dataclass(frozen=True)
class Trend:
    slope: float  # relative change per month
    label: str  # rising | flat | saturated


def month_of(day: date) -> date:
    return day.replace(day=1)


def last_months(as_of: date, count: int = WINDOW_MONTHS) -> list[date]:
    """The first days of the last `count` months, oldest first, ending with as_of's month."""
    year, month = as_of.year, as_of.month
    months = []
    for _ in range(count):
        months.append(date(year, month, 1))
        year, month = (year, month - 1) if month > 1 else (year - 1, 12)
    return months[::-1]


def monthly_series(
    cards: Iterable[tuple[date | None, int]], as_of: date, count: int = WINDOW_MONTHS
) -> list[MonthStat]:
    """cards: (published date, number of sources) per card of one niche."""
    months = last_months(as_of, count)
    launches = dict.fromkeys(months, 0)
    mentions = dict.fromkeys(months, 0)
    for published, sources in cards:
        if published is None:
            continue
        key = month_of(published)
        if key in launches:
            launches[key] += 1
            mentions[key] += sources
    return [MonthStat(m, launches[m], mentions[m]) for m in months]


def classify(series: list[MonthStat]) -> Trend:
    counts = np.array([s.launches for s in series], dtype=float)
    total = counts.sum()
    if len(counts) < 2 or total < MIN_CARDS:
        return Trend(0.0, "flat")
    slope = float(np.polyfit(np.arange(len(counts)), counts, 1)[0]) / counts.mean()
    slope = round(slope, 4)
    if slope >= RISING:
        return Trend(slope, "rising")
    if slope <= -RISING and total >= SATURATED_MIN:
        return Trend(slope, "saturated")
    return Trend(slope, "flat")
