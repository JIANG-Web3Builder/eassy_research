from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.backtest import BacktestParams, buy_and_hold_curve, run_orb_backtest
from orb_replicator.config import load_config
from orb_replicator.metrics import performance_summary, trade_summary
from orb_replicator.plots import plot_daily_pnl_r, plot_drawdown, plot_equity_curves


def make_synthetic_bars(symbol: str, days: int = 40, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    sessions = pd.bdate_range("2024-01-02", periods=days)
    rows = []
    index = []
    price = 100.0 if symbol == "QQQ" else 40.0
    leverage_scale = 1.0 if symbol == "QQQ" else 3.0
    for day_i, day in enumerate(sessions):
        times = pd.date_range(f"{day.date()} 09:30", periods=78, freq="5min", tz="America/New_York")
        first_direction = 1 if day_i % 2 == 0 else -1
        day_noise = rng.normal(0, 0.0015 * leverage_scale, size=len(times))
        drift = np.linspace(0, first_direction * 0.012 * leverage_scale, len(times))
        intraday = price * (1 + drift + np.cumsum(day_noise))
        intraday = np.maximum(intraday, 1.0)
        open_prices = np.r_[price, intraday[:-1]]
        close_prices = intraday
        high_prices = np.maximum(open_prices, close_prices) * (1 + np.abs(rng.normal(0.0008, 0.0003, len(times))))
        low_prices = np.minimum(open_prices, close_prices) * (1 - np.abs(rng.normal(0.0008, 0.0003, len(times))))
        if first_direction == 1:
            close_prices[0] = open_prices[0] * 1.003
            high_prices[0] = max(high_prices[0], close_prices[0])
            low_prices[0] = min(low_prices[0], open_prices[0] * 0.998)
        else:
            close_prices[0] = open_prices[0] * 0.997
            low_prices[0] = min(low_prices[0], close_prices[0])
            high_prices[0] = max(high_prices[0], open_prices[0] * 1.002)
        for ts, o, h, l, c in zip(times, open_prices, high_prices, low_prices, close_prices):
            index.append(ts)
            rows.append({"open": o, "high": h, "low": l, "close": c, "volume": int(rng.integers(100_000, 500_000)), "symbol": symbol})
        price = close_prices[-1]
    return pd.DataFrame(rows, index=pd.DatetimeIndex(index, name="datetime"))


def main() -> None:
    cfg = load_config(ROOT / "config" / "default.yaml")
    params = BacktestParams(
        starting_capital=cfg.starting_capital,
        risk_fraction=cfg.risk_fraction,
        max_leverage=cfg.max_leverage,
        commission_per_share=cfg.commission_per_share,
        profit_target_r=cfg.profit_target_r,
        session_start=cfg.session_start,
        session_end=cfg.session_end,
        slippage_per_share=cfg.slippage_per_share,
    )
    reports = ROOT / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    curves = {}
    metrics_rows = []
    for symbol in cfg.symbols:
        bars = make_synthetic_bars(symbol)
        bars.reset_index().to_csv(reports / f"synthetic_bars_{symbol}.csv", index=False)
        trades, curve = run_orb_backtest(bars, params, symbol=symbol)
        trades.to_csv(reports / f"synthetic_trades_{symbol}.csv", index=False)
        curve.to_csv(reports / f"synthetic_equity_orb_{symbol}.csv")
        curves[f"ORB {symbol}"] = curve
        daily_close = bars["close"].groupby(bars.index.date).last()
        daily_close.index = pd.to_datetime(daily_close.index)
        bh = buy_and_hold_curve(daily_close, cfg.starting_capital)
        curves[f"Buy & Hold {symbol}"] = bh
        metrics_rows.append({"strategy": f"ORB {symbol}", **performance_summary(curve, cfg.annualization_days), **trade_summary(trades)})
        metrics_rows.append({"strategy": f"Buy & Hold {symbol}", **performance_summary(bh, cfg.annualization_days)})
        plot_daily_pnl_r(trades, reports / f"synthetic_daily_pnl_r_{symbol}.png", f"Synthetic Daily PnL in R - ORB {symbol}")
        plot_drawdown(curve, reports / f"synthetic_drawdown_orb_{symbol}.png", f"Synthetic Drawdown - ORB {symbol}")
    metrics = pd.DataFrame(metrics_rows)
    metrics.to_csv(reports / "metrics_synthetic_smoke.csv", index=False)
    plot_equity_curves(curves, reports / "synthetic_equity_curves.png", "Synthetic ORB Smoke Test")
    print(metrics.to_string(index=False))
    print(f"\nSaved synthetic smoke outputs to: {reports}")


if __name__ == "__main__":
    main()
