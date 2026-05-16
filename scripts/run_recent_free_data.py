from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.backtest import BacktestParams, buy_and_hold_curve, run_orb_backtest
from orb_replicator.config import load_config
from orb_replicator.data import download_recent_intraday_yfinance
from orb_replicator.metrics import alpha_beta, format_percent, performance_summary, trade_summary
from orb_replicator.plots import plot_daily_pnl_r, plot_drawdown, plot_equity_curves


def build_params(config_path: Path) -> BacktestParams:
    cfg = load_config(config_path)
    return BacktestParams(
        starting_capital=cfg.starting_capital,
        risk_fraction=cfg.risk_fraction,
        max_leverage=cfg.max_leverage,
        commission_per_share=cfg.commission_per_share,
        profit_target_r=cfg.profit_target_r,
        session_start=cfg.session_start,
        session_end=cfg.session_end,
        slippage_per_share=cfg.slippage_per_share,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run approximate ORB replication on recent free intraday data.")
    parser.add_argument("--config", default=str(ROOT / "config" / "default.yaml"))
    parser.add_argument("--period", default="60d", help="Yahoo intraday lookback, e.g. 30d or 60d")
    parser.add_argument("--interval", default="5m")
    args = parser.parse_args()

    cfg = load_config(args.config)
    params = build_params(Path(args.config))
    reports = ROOT / "reports"
    raw_dir = ROOT / "data" / "raw"
    reports.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    curves: dict[str, pd.DataFrame] = {}
    metrics_rows: list[dict] = []
    notes: list[str] = []
    download_errors: list[str] = []
    qqq_bh_returns = None

    for symbol in cfg.symbols:
        print(f"Downloading recent {args.interval} data for {symbol} ({args.period})...")
        try:
            bars = download_recent_intraday_yfinance(symbol, interval=args.interval, period=args.period, timezone=cfg.session_timezone)
        except Exception as exc:
            message = f"{symbol}: {type(exc).__name__}: {exc}"
            download_errors.append(message)
            print(f"Skipped {message}")
            continue
        bars.reset_index().to_csv(raw_dir / f"{symbol}_{args.interval}_{args.period}.csv", index=False)
        trades, equity_curve = run_orb_backtest(bars, params, symbol=symbol)
        trades.to_csv(reports / f"trades_{symbol}.csv", index=False)
        equity_curve.to_csv(reports / f"equity_orb_{symbol}.csv")
        curves[f"ORB {symbol}"] = equity_curve

        daily_close = bars["close"].groupby(bars.index.date).last()
        daily_close.index = pd.to_datetime(daily_close.index)
        bh = buy_and_hold_curve(daily_close, cfg.starting_capital)
        bh.to_csv(reports / f"equity_buy_hold_{symbol}.csv")
        curves[f"Buy & Hold {symbol}"] = bh
        if symbol.upper() == "QQQ":
            qqq_bh_returns = bh["daily_return"]

        perf = performance_summary(equity_curve, cfg.annualization_days)
        tr = trade_summary(trades)
        metrics_rows.append({"strategy": f"ORB {symbol}", **perf, **tr})
        metrics_rows.append({"strategy": f"Buy & Hold {symbol}", **performance_summary(bh, cfg.annualization_days)})
        plot_daily_pnl_r(trades, reports / f"daily_pnl_r_{symbol}.png", f"Daily PnL in R - ORB {symbol}")
        plot_drawdown(equity_curve, reports / f"drawdown_orb_{symbol}.png", f"Drawdown - ORB {symbol}")

        if qqq_bh_returns is not None:
            ab = alpha_beta(equity_curve["daily_return"], qqq_bh_returns, cfg.annualization_days)
            notes.append(
                f"ORB {symbol}: alpha={format_percent(ab['annualized_alpha'])}, beta={ab['beta']:.3f}, "
                f"alpha p-value={ab['alpha_pvalue']:.4f}"
            )

    metrics = pd.DataFrame(metrics_rows)
    metrics.to_csv(reports / "metrics_recent_free_data.csv", index=False)
    if curves:
        plot_equity_curves(curves, reports / "equity_curves_recent_free_data.png", "Approximate ORB Replication on Recent Free Intraday Data")
    if metrics.empty:
        table_text = "No metrics were generated because no intraday data could be downloaded."
    else:
        try:
            table_text = metrics.to_markdown(index=False)
        except ImportError:
            table_text = "```text\n" + metrics.to_string(index=False) + "\n```"

    lines = [
        "# Recent Free-Data ORB Replication Report",
        "",
        "This report is an approximate smoke replication using recent free intraday data, not a full 2016-2023 paper replication.",
        "",
        f"Data period requested from Yahoo/yfinance: `{args.period}` at `{args.interval}` interval.",
        "",
        "## Download Status",
        "",
        *(f"- {error}" for error in download_errors),
        "",
        "## Metrics",
        "",
        table_text,
        "",
        "## Alpha/Beta Notes",
        "",
        *(f"- {note}" for note in notes),
        "",
        "## Interpretation",
        "",
        "If ORB QQQ/TQQQ total return and risk-adjusted metrics exceed buy-and-hold over this recent sample, the recent window shows a positive赚钱效应. A robust conclusion about the paper period still requires importing full 2016-2023 intraday data.",
    ]
    (reports / "report_recent_free_data.md").write_text("\n".join(lines), encoding="utf-8")
    if metrics.empty:
        print("No metrics generated. See reports/report_recent_free_data.md for download errors.")
    else:
        print(metrics.to_string(index=False))
    print(f"\nSaved outputs to: {reports}")


if __name__ == "__main__":
    main()
