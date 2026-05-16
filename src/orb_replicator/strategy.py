from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class ORBTradePlan:
    date: pd.Timestamp
    direction: int
    entry_time: pd.Timestamp
    entry_price: float
    stop_price: float
    target_price: float | None
    risk_per_share: float


def build_daily_trade_plan(day_bars: pd.DataFrame, profit_target_r: float | None = 10.0) -> ORBTradePlan | None:
    if len(day_bars) < 2:
        return None
    first = day_bars.iloc[0]
    second = day_bars.iloc[1]
    if first["close"] == first["open"]:
        return None
    direction = 1 if first["close"] > first["open"] else -1
    entry_price = float(second["open"])
    stop_price = float(first["low"] if direction == 1 else first["high"])
    risk_per_share = entry_price - stop_price if direction == 1 else stop_price - entry_price
    if risk_per_share <= 0:
        return None
    target_price = None
    if profit_target_r is not None:
        target_price = entry_price + direction * profit_target_r * risk_per_share
    return ORBTradePlan(
        date=pd.Timestamp(day_bars.index[0].date()),
        direction=direction,
        entry_time=day_bars.index[1],
        entry_price=entry_price,
        stop_price=stop_price,
        target_price=target_price,
        risk_per_share=float(risk_per_share),
    )


def infer_exit(day_bars: pd.DataFrame, plan: ORBTradePlan, session_end: str = "16:00") -> tuple[pd.Timestamp, float, str]:
    after_entry = day_bars.loc[day_bars.index >= plan.entry_time]
    if after_entry.empty:
        return plan.entry_time, plan.entry_price, "no_exit_bar"
    for ts, bar in after_entry.iterrows():
        if plan.direction == 1:
            stop_hit = float(bar["low"]) <= plan.stop_price
            target_hit = plan.target_price is not None and float(bar["high"]) >= plan.target_price
        else:
            stop_hit = float(bar["high"]) >= plan.stop_price
            target_hit = plan.target_price is not None and float(bar["low"]) <= plan.target_price
        if stop_hit and target_hit:
            return ts, plan.stop_price, "stop_and_target_same_bar_stop_first"
        if stop_hit:
            return ts, plan.stop_price, "stop"
        if target_hit:
            return ts, float(plan.target_price), "target"
    last = after_entry.iloc[-1]
    return after_entry.index[-1], float(last["close"]), "eod"
