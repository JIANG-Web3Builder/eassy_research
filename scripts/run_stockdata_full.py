from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.backtest import BacktestParams, buy_and_hold_curve, run_orb_backtest
from orb_replicator.config import load_config
from orb_replicator.data import StockDataUsageLimitError, download_stockdata_intraday, load_ohlcv_csv, resample_to_5m
from orb_replicator.metrics import alpha_beta, format_percent, performance_summary, trade_summary
from orb_replicator.plots import plot_daily_pnl_r, plot_drawdown, plot_equity_curves


def make_params(cfg) -> BacktestParams:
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


def get_stockdata_bars(symbol: str, cfg, raw_dir: Path, refresh: bool, adjusted: bool, chunk_days: int, start_date: str, end_date: str) -> tuple[pd.DataFrame, str, str]:
    endpoint_label = "adjusted" if adjusted else "unadjusted"
    one_min_path = raw_dir / f"{symbol}_stockdata_{endpoint_label}_1m_{start_date}_{end_date}.csv"
    five_min_path = raw_dir / f"{symbol}_stockdata_{endpoint_label}_5m_{start_date}_{end_date}.csv"
    if five_min_path.exists() and not refresh:
        return load_ohlcv_csv(five_min_path, symbol=symbol, timezone=cfg.session_timezone), endpoint_label, "complete cached"
    if one_min_path.exists() and not refresh:
        one_min = load_ohlcv_csv(one_min_path, symbol=symbol, timezone=cfg.session_timezone)
    else:
        print(f"Downloading {symbol} 1-minute StockData {endpoint_label} bars from {start_date} to {end_date}...")
        try:
            one_min = download_stockdata_intraday(
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
                adjusted=adjusted,
                chunk_days=chunk_days,
                timezone=cfg.session_timezone,
            )
        except StockDataUsageLimitError as exc:
            if exc.partial_data is None or exc.partial_data.empty:
                raise
            one_min = exc.partial_data
            partial_end = one_min.index.max().strftime("%Y-%m-%d")
            partial_one_min_path = raw_dir / f"{symbol}_stockdata_{endpoint_label}_1m_{start_date}_{partial_end}_partial.csv"
            partial_five_min_path = raw_dir / f"{symbol}_stockdata_{endpoint_label}_5m_{start_date}_{partial_end}_partial.csv"
            one_min.reset_index().to_csv(partial_one_min_path, index=False)
            five_min = resample_to_5m(one_min)
            five_min.reset_index().to_csv(partial_five_min_path, index=False)
            return five_min, endpoint_label, f"partial through {partial_end}: {exc}"
        except ValueError as exc:
            if adjusted and "endpoint_access_restricted" in str(exc):
                print(f"Adjusted endpoint unavailable for {symbol}; falling back to unadjusted endpoint.")
                return get_stockdata_bars(symbol, cfg, raw_dir, refresh=refresh, adjusted=False, chunk_days=chunk_days, start_date=start_date, end_date=end_date)
            raise
        one_min.reset_index().to_csv(one_min_path, index=False)
    five_min = resample_to_5m(one_min)
    five_min.reset_index().to_csv(five_min_path, index=False)
    return five_min, endpoint_label, "complete"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run full ORB replication using StockData intraday data.")
    parser.add_argument("--config", default=str(ROOT / "config" / "default.yaml"))
    parser.add_argument("--refresh", action="store_true", help="Re-download StockData raw data even if cached CSV exists")
    parser.add_argument("--unadjusted", action="store_true", help="Use unadjusted StockData endpoint instead of adjusted endpoint")
    parser.add_argument("--chunk-days", type=int, default=7, help="StockData max date range per request")
    parser.add_argument("--start-date", default=None, help="Override config start_date")
    parser.add_argument("--end-date", default=None, help="Override config end_date")
    args = parser.parse_args()

    cfg = load_config(args.config)
    start_date = args.start_date or cfg.start_date
    end_date = args.end_date or cfg.end_date
    params = make_params(cfg)
    raw_dir = ROOT / "data" / "raw"
    reports = ROOT / "reports"
    raw_dir.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)

    curves: dict[str, pd.DataFrame] = {}
    metrics_rows: list[dict] = []
    notes: list[str] = []
    endpoint_labels: dict[str, str] = {}
    data_status: dict[str, str] = {}
    qqq_bh_returns = None

    for symbol in cfg.symbols:
        bars, endpoint_label, status = get_stockdata_bars(symbol, cfg, raw_dir, refresh=args.refresh, adjusted=not args.unadjusted, chunk_days=args.chunk_days, start_date=start_date, end_date=end_date)
        endpoint_labels[symbol] = endpoint_label
        data_status[symbol] = status
        trades, curve = run_orb_backtest(bars, params, symbol=symbol)
        trades.to_csv(reports / f"stockdata_trades_{symbol}.csv", index=False)
        curve.to_csv(reports / f"stockdata_equity_orb_{symbol}.csv")
        curves[f"ORB {symbol}"] = curve

        daily_close = bars["close"].groupby(bars.index.date).last()
        daily_close.index = pd.to_datetime(daily_close.index)
        buy_hold = buy_and_hold_curve(daily_close, cfg.starting_capital)
        buy_hold.to_csv(reports / f"stockdata_equity_buy_hold_{symbol}.csv")
        curves[f"Buy & Hold {symbol}"] = buy_hold

        perf = performance_summary(curve, cfg.annualization_days)
        tr = trade_summary(trades)
        bh_perf = performance_summary(buy_hold, cfg.annualization_days)
        metrics_rows.append({"strategy": f"ORB {symbol}", **perf, **tr})
        metrics_rows.append({"strategy": f"Buy & Hold {symbol}", **bh_perf})
        plot_daily_pnl_r(trades, reports / f"stockdata_daily_pnl_r_{symbol}.png", f"Daily PnL in R - StockData ORB {symbol}")
        plot_drawdown(curve, reports / f"stockdata_drawdown_orb_{symbol}.png", f"Drawdown - StockData ORB {symbol}")

        if symbol.upper() == "QQQ":
            qqq_bh_returns = buy_hold["daily_return"]
        if qqq_bh_returns is not None:
            ab = alpha_beta(curve["daily_return"], qqq_bh_returns, cfg.annualization_days)
            metrics_rows[-2].update(ab)
            notes.append(
                f"ORB {symbol}: annualized alpha={format_percent(ab['annualized_alpha'])}, beta={ab['beta']:.3f}, "
                f"alpha p-value={ab['alpha_pvalue']:.4f}"
            )

    metrics = pd.DataFrame(metrics_rows)
    metrics.to_csv(reports / "stockdata_metrics_full.csv", index=False)
    plot_equity_curves(curves, reports / "stockdata_equity_curves_full.png", f"StockData ORB Replication {start_date} to {end_date}")

    interpretation = []
    for _, row in metrics[metrics["strategy"].str.startswith("ORB")].iterrows():
        strategy = row["strategy"]
        symbol = strategy.split()[-1]
        bh = metrics[metrics["strategy"] == f"Buy & Hold {symbol}"]
        if not bh.empty and pd.notna(row["total_return"]):
            edge = row["total_return"] - float(bh.iloc[0]["total_return"])
            label = "shows a positive赚钱效应 versus buy-and-hold" if edge > 0 else "does not beat buy-and-hold in this sample"
            interpretation.append(f"- {strategy} {label}; excess total return = {format_percent(edge)}.")

    try:
        table_text = metrics.to_markdown(index=False)
    except ImportError:
        table_text = "```text\n" + metrics.to_string(index=False) + "\n```"
    lines = [
        "# StockData Full ORB Replication Report",
        "",
        f"Sample: `{start_date}` to `{end_date}`.",
        f"Source: StockData.org intraday endpoint(s) {endpoint_labels}, resampled from 1-minute bars to 5-minute bars.",
        f"Data status: {data_status}.",
        "",
        "## Metrics",
        "",
        table_text,
        "",
        "## Alpha/Beta Notes",
        "",
        *(f"- {note}" for note in notes),
        "",
        "## Profitability Interpretation",
        "",
        *interpretation,
        "",
        "## Caveats",
        "",
        "- Direct comparison with the SSRN paper is affected by data vendor differences, current endpoint adjustment method, holidays/early closes, and the conservative stop-first rule for ambiguous bars.",
        "- The code assumes no slippage by default, matching the paper's baseline assumption.",
    ]
    (reports / "stockdata_report_full.md").write_text("\n".join(lines), encoding="utf-8")
    print(metrics.to_string(index=False))
    print(f"\nSaved StockData replication outputs to: {reports}")


if __name__ == "__main__":
    main()
