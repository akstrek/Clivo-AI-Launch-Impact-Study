"""
tests/test_event_label.py
--------------------------
Pins `api.main._event_label`'s ACTUAL current behavior (verified by running
the real function, not by re-deriving it from the plan's prose -- the plan's
own worked example for the weekly pre-launch boundary turned out to be off by
one, see the -28d case below).

No frontend code string-matches specific numbered labels from this endpoint's
`event` field (`grep -rn "post_launch" src/` only turns up
`src/components/corpus/FilterSidebar.tsx`, which defines its own independent
corpus-filter preset values, not a consumer of `/api/signals/*` `event`
values; `SignalExplorer.tsx` only checks `event === 'launch_week' ||
event === 'launch_month'`). So pinning current behavior here, without
changing `_event_label` itself, is safe.
"""

import pandas as pd
import pytest

from api.main import _event_label

LAUNCH_DATE = "2025-05-22"  # a Thursday


def _week(offset_days: int) -> pd.Timestamp:
    return pd.Timestamp(LAUNCH_DATE) + pd.Timedelta(days=offset_days)


# ---------------------------------------------------------------------------
# Weekly path
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("offset_days,expected", [
    (0, "launch_week"),
    (6, "launch_week"),
    (7, "post_launch_2w"),   # current formula: diff // 7 + 1 labels day 7 as week 2
    (13, "post_launch_2w"),
    (14, "post_launch_3w"),
    (84, "post_launch_13w"),
    (85, None),
    (-1, "pre_launch_1w"),
    (-7, "pre_launch_2w"),
    (-27, "pre_launch_4w"),
    (-28, "pre_launch_5w"),  # NOTE: plan text says pre_launch_4w here -- actual
                              # code gives pre_launch_5w; pinning the real behavior.
    (-29, None),
])
def test_event_label_weekly(offset_days, expected):
    week = _week(offset_days)
    assert _event_label(week, LAUNCH_DATE, "weekly") == expected


def test_event_label_none_launch_date():
    assert _event_label(_week(0), None, "weekly") is None


# ---------------------------------------------------------------------------
# Monthly path
# ---------------------------------------------------------------------------


MONTHLY_LAUNCH = "2025-08-07"
MONTHLY_BASE = pd.Timestamp("2025-08-01")


def _month(offset_months: int) -> pd.Timestamp:
    return MONTHLY_BASE + pd.DateOffset(months=offset_months)


@pytest.mark.parametrize("offset_months,expected", [
    (0, "launch_month"),
    (-4, "pre_launch_4m"),
    (-5, None),
    (9, "post_launch_9m"),
    (10, None),
])
def test_event_label_monthly(offset_months, expected):
    week = _month(offset_months)
    assert _event_label(week, MONTHLY_LAUNCH, "monthly") == expected


def test_event_label_monthly_none_launch_date():
    assert _event_label(_month(0), None, "monthly") is None
