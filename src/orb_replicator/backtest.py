from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .data import filter_regular_session
from .strategy import build_daily_trade_plan, infer_exit


@dataclass(frozen=True)
class BacktestParams:
    starting_capital: float = 25000.0
    risk_fraction: float = 0.01
    max_leverage: float | None = 4.0
    commission_per_share: float = 0.0005
    profit_target_r: float | None = 10.0
    session_start: str = "09:30"
    session_end: str = "16:00"
    slippage_per_share: float = 0.0


def calculate_shares(account_equity: float, entry_price: float, risk_per_share: float, risk_fraction: float, max_leverage: float | None) -> tuple[int, bool, float]:
    risk_shares = account_equity * risk_fraction / risk_per_share
    if max_leverage is None:
        shares_float = risk_shares
        leverage_capped = False
        cap_ratio = 1.0
    else:
        leverage_shares = account_equity * max_leverage / entry_price
        shares_float = min(risk_shares, leverage_shares)
        leverage_capped = leverage_shares < risk_shares
        cap_ratio = leverage_shares / risk_shares if risk_shares > 0 else np.nan
    shares = int(np.floor(max(shares_float, 0.0)))
    return shares, leverage_capped, float(cap_ratio)


def run_orb_backtest(bars: pd.DataFrame, params: BacktestParams, symbol: str = "") -> tuple[pd.DataFrame, pd.DataFrame]:
    session = filter_regular_session(bars, params.session_start, params.session_end)
    equity = float(params.starting_capital)
    trade_rows: list[dict] = []
    equity_rows: list[dict] = []
    for _, day_bars in session.groupby(session.index.date):
        plan = build_daily_trade_plan(day_bars, params.profit_target_r)
        date = pd.Timestamp(day_bars.index[0].date())
        start_equity = equity
        if plan is None:
            equity_rows.append({"date": date, "equity_start": start_equity, "equity": equity, "daily_return": 0.0, "pnl": 0.0, "traded": False})
            continue
        shares, leverage_capped, cap_ratio = calculate_shares(
            equity,
            plan.entry_price,
            plan.risk_per_share,
            params.risk_fraction,
            params.max_leverage,
        )
        if shares <= 0:
            equity_rows.append({"date": date, "equity_start": start_equity, "equity": equity, "daily_return": 0.0, "pnl": 0.0, "traded": False})
            continue
        exit_time, exit_price, exit_reason = infer_exit(day_bars, plan, params.session_end)
        entry_fill = plan.entry_price + plan.direction * params.slippage_per_share
        exit_fill = exit_price - plan.direction * params.slippage_per_share
        gross_pnl = plan.direction * shares * (exit_fill - entry_fill)
        commission = 2.0 * shares * params.commission_per_share
        net_pnl = gross_pnl - commission
        equity += net_pnl
        daily_return = net_pnl / start_equity if start_equity else 0.0
        r_budget = start_equity * params.risk_fraction
        pnl_r = net_pnl / r_budget if r_budget else np.nan
        trade_rows.append(
            {
                "symbol": symbol,
                "date": date,
                "direction": "long" if plan.direction == 1 else "short",
                "entry_time": plan.entry_time,
                "exit_time": exit_time,
                "entry_price": plan.entry_price,
                "exit_price": exit_price,
                "stop_price": plan.stop_price,
                "target_price": plan.target_price,
                "risk_per_share": plan.risk_per_share,
                "shares": shares,
                "gross_pnl": gross_pnl,
                "commission": commission,
                "net_pnl": net_pnl,
                "pnl_r": pnl_r,
                "return": daily_return,
                "equity_start": start_equity,
                "equity_end": equity,
                "exit_reason": exit_reason,
                "leverage_capped": leverage_capped,
                "cap_ratio": cap_ratio,
            }
        )
        equity_rows.append({"date": date, "equity_start": start_equity, "equity": equity, "daily_return": daily_return, "pnl": net_pnl, "traded": True})
    trades = pd.DataFrame(trade_rows)
    equity_curve = pd.DataFrame(equity_rows)
    if not equity_curve.empty:
        equity_curve = equity_curve.set_index("date").sort_index()
    return trades, equity_curve


def buy_and_hold_curve(daily_prices: pd.Series, starting_capital: float = 25000.0) -> pd.DataFrame:
    prices = daily_prices.dropna().astype(float)
    if prices.empty:
        return pd.DataFrame(columns=["equity", "daily_return"])
    equity = starting_capital * prices / prices.iloc[0]
    out = pd.DataFrame({"equity_start": starting_capital, "equity": equity})
    out["daily_return"] = out["equity"].pct_change().fillna(0.0)
    return out
