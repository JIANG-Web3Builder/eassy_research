import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.strategy import build_daily_trade_plan, infer_exit


def make_bars(rows):
    idx = pd.date_range("2024-01-02 09:30", periods=len(rows), freq="5min", tz="America/New_York")
    return pd.DataFrame(rows, index=idx)


def test_long_plan_uses_first_low_and_second_open():
    bars = make_bars([
        {"open": 100, "high": 102, "low": 99, "close": 101, "volume": 1},
        {"open": 101.5, "high": 103, "low": 101, "close": 102, "volume": 1},
    ])
    plan = build_daily_trade_plan(bars, 10)
    assert plan.direction == 1
    assert plan.entry_price == 101.5
    assert plan.stop_price == 99
    assert plan.risk_per_share == 2.5
    assert plan.target_price == 126.5


def test_short_plan_uses_first_high_and_second_open():
    bars = make_bars([
        {"open": 100, "high": 102, "low": 98, "close": 99, "volume": 1},
        {"open": 98.5, "high": 99, "low": 97, "close": 97.5, "volume": 1},
    ])
    plan = build_daily_trade_plan(bars, 10)
    assert plan.direction == -1
    assert plan.entry_price == 98.5
    assert plan.stop_price == 102
    assert plan.risk_per_share == 3.5
    assert plan.target_price == 63.5


def test_doji_has_no_trade():
    bars = make_bars([
        {"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1},
        {"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1},
    ])
    assert build_daily_trade_plan(bars, 10) is None


def test_stop_before_target_when_same_bar():
    bars = make_bars([
        {"open": 100, "high": 102, "low": 99, "close": 101, "volume": 1},
        {"open": 101, "high": 130, "low": 98, "close": 120, "volume": 1},
    ])
    plan = build_daily_trade_plan(bars, 10)
    _, exit_price, reason = infer_exit(bars, plan)
    assert exit_price == 99
    assert reason == "stop_and_target_same_bar_stop_first"
