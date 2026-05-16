from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class ORBConfig:
    symbols: tuple[str, ...]
    start_date: str
    end_date: str
    intraday_interval: str
    opening_range_minutes: int
    starting_capital: float
    risk_fraction: float
    max_leverage: float | None
    commission_per_share: float
    profit_target_r: float | None
    session_timezone: str
    session_start: str
    session_end: str
    slippage_per_share: float
    annualization_days: int


def load_config(path: str | Path) -> ORBConfig:
    with Path(path).open("r", encoding="utf-8") as f:
        raw: dict[str, Any] = yaml.safe_load(f)
    return ORBConfig(
        symbols=tuple(raw.get("symbols", ["QQQ", "TQQQ"])),
        start_date=str(raw["start_date"]),
        end_date=str(raw["end_date"]),
        intraday_interval=str(raw.get("intraday_interval", "5m")),
        opening_range_minutes=int(raw.get("opening_range_minutes", 5)),
        starting_capital=float(raw.get("starting_capital", 25000.0)),
        risk_fraction=float(raw.get("risk_fraction", 0.01)),
        max_leverage=None if raw.get("max_leverage") is None else float(raw.get("max_leverage")),
        commission_per_share=float(raw.get("commission_per_share", 0.0005)),
        profit_target_r=None if raw.get("profit_target_r") is None else float(raw.get("profit_target_r")),
        session_timezone=str(raw.get("session_timezone", "America/New_York")),
        session_start=str(raw.get("session_start", "09:30")),
        session_end=str(raw.get("session_end", "16:00")),
        slippage_per_share=float(raw.get("slippage_per_share", 0.0)),
        annualization_days=int(raw.get("annualization_days", 252)),
    )
