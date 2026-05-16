import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.backtest import calculate_shares


def test_calculate_shares_risk_based_without_cap():
    shares, capped, ratio = calculate_shares(25000, 100, 2.5, 0.01, 4)
    assert shares == 100
    assert capped is False
    assert ratio == 10


def test_calculate_shares_leverage_cap():
    shares, capped, ratio = calculate_shares(25000, 100, 0.1, 0.01, 4)
    assert shares == 1000
    assert capped is True
    assert ratio == 0.4


def test_calculate_shares_unconstrained():
    shares, capped, ratio = calculate_shares(25000, 100, 0.1, 0.01, None)
    assert shares == 2500
    assert capped is False
    assert ratio == 1.0
