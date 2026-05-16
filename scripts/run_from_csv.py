from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.backtest import BacktestParams, buy_and_hold_curve, run_orb_backtest
from orb_replicator.config import load_config
from orb_replicator.data import load_ohlcv_csv, resample_to_5m
from orb_replicator.metrics import alpha_beta, performance_summary, trade_summary
from orb_replicator.plots import plot_daily_pnl_r, plot_drawdown, plot_equity_curves


def main() -> None:
    parser = argparse.ArgumentParser(description="Run ORB replication from local OHLCV CSV files.")
    parser.add_argument("--config", default=str(ROOT / "config" / "default.yaml"))
    parser.add_argument("--qqq", required=True, help="Path to QQQ 1m or 5m CSV")
    parser.add_argument("--tqqq", default=None, help="Optional path to TQQQ 1m or 5m CSV")
    parser.add_argument("--input-interval", choices=["1m", "5m"], default="5m")
    args = parser.parse_args()

    cfg = load_config(args.config)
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
    input_map = {"QQQ": args.qqq}
    if args.tqqq:
        input_map["TQQQ"] = args.tqqq

    curves: dict[str, pd.DataFrame] = {}
    metrics_rows: list[dict] = []
    qqq_returns = None

    for symbol, path in input_map.items():
        bars = load_ohlcv_csv(path, symbol=symbol, timezone=cfg.session_timezone)
        if args.input_interval == "1m":
            bars = resample_to_5m(bars)
        trades, curve = run_orb_backtest(bars, params, symbol=symbol)
        trades.to_csv(reports / f"trades_{symbol}_csv.csv", index=False)
        curve.to_csv(reports / f"equity_orb_{symbol}_csv.csv")
        curves[f"ORB {symbol}"] = curve
        daily_close = bars["close"].groupby(bars.index.date).last()
        daily_close.index = pd.to_datetime(daily_close.index)
        bh = buy_and_hold_curve(daily_close, cfg.starting_capital)
        curves[f"Buy & Hold {symbol}"] = bh
        metrics_rows.append({"strategy": f"ORB {symbol}", **performance_summary(curve, cfg.annualization_days), **trade_summary(trades)})
        metrics_rows.append({"strategy": f"Buy & Hold {symbol}", **performance_summary(bh, cfg.annualization_days)})
        plot_daily_pnl_r(trades, reports / f"daily_pnl_r_{symbol}_csv.png", f"Daily PnL in R - ORB {symbol}")
        plot_drawdown(curve, reports / f"drawdown_orb_{symbol}_csv.png", f"Drawdown - ORB {symbol}")
        if symbol == "QQQ":
            qqq_returns = bh["daily_return"]
        if qqq_returns is not None:
            metrics_rows[-2].update(alpha_beta(curve["daily_return"], qqq_returns, cfg.annualization_days))

    metrics = pd.DataFrame(metrics_rows)
    metrics.to_csv(reports / "metrics_from_csv.csv", index=False)
    plot_equity_curves(curves, reports / "equity_curves_from_csv.png", "ORB Replication from Local CSV")
    print(metrics.to_string(index=False))
    print(f"\nSaved outputs to: {reports}")


if __name__ == "__main__":
    main()
