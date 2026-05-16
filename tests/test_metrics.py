import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.metrics import max_drawdown, performance_summary


def test_max_drawdown():
    equity = pd.Series([100, 120, 90, 150])
    assert round(max_drawdown(equity), 4) == -0.25


def test_performance_summary_fields():
    curve = pd.DataFrame({"equity": [100, 101, 102], "daily_return": [0, 0.01, 0.00990099]})
    summary = performance_summary(curve)
    assert set(summary) == {"total_return", "yearly_return", "volatility", "sharpe", "max_drawdown"}
    assert round(summary["total_return"], 4) == 0.02
