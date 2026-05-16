from __future__ import annotations

import pandas as pd

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]
REQUIRED_COLUMNS = ["datetime", "open", "high", "low", "close", "volume"]


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out.columns = [str(c).strip().lower().replace(" ", "_") for c in out.columns]
    aliases = {
        "date": "datetime",
        "timestamp": "datetime",
        "time": "datetime",
        "adj_close": "adj_close",
    }
    out = out.rename(columns={k: v for k, v in aliases.items() if k in out.columns})
    return out


def ensure_datetime_index(df: pd.DataFrame, timezone: str) -> pd.DataFrame:
    out = normalize_columns(df)
    if "datetime" in out.columns:
        dt = pd.to_datetime(out.pop("datetime"), errors="coerce")
        out.index = dt
    elif not isinstance(out.index, pd.DatetimeIndex):
        raise ValueError("Data must include a datetime column or a DatetimeIndex")
    if out.index.hasnans:
        raise ValueError("Datetime contains unparsable values")
    if out.index.tz is None:
        out.index = out.index.tz_localize(timezone)
    else:
        out.index = out.index.tz_convert(timezone)
    out.index.name = "datetime"
    return out.sort_index()


def validate_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    missing = [c for c in OHLCV_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing OHLCV columns: {missing}")
    out = df.copy()
    out = out[~out.index.duplicated(keep="last")]
    for col in OHLCV_COLUMNS:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    if out[OHLCV_COLUMNS].isna().any().any():
        raise ValueError("OHLCV data contains NaN after numeric conversion")
    if (out[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Price columns must be positive")
    return out.sort_index()
