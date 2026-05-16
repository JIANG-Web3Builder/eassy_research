from __future__ import annotations

import os
from pathlib import Path
from collections.abc import Iterator

import pandas as pd
import requests

from .schema import OHLCV_COLUMNS, ensure_datetime_index, validate_ohlcv


class StockDataUsageLimitError(ValueError):
    def __init__(self, message: str, partial_data: pd.DataFrame | None = None):
        super().__init__(message)
        self.partial_data = partial_data


def _concat_stockdata_frames(frames: list[pd.DataFrame], symbol: str) -> pd.DataFrame:
    out = pd.concat(frames).sort_index()
    out = out[~out.index.duplicated(keep="last")]
    out["symbol"] = symbol.upper()
    return validate_ohlcv(out)


def download_recent_intraday_yfinance(symbol: str, interval: str = "5m", period: str = "60d", timezone: str = "America/New_York") -> pd.DataFrame:
    try:
        import yfinance as yf
    except ImportError as exc:
        raise ImportError("Install dependencies with: pip install -r requirements.txt") from exc
    raw = yf.download(symbol, period=period, interval=interval, auto_adjust=True, prepost=False, progress=False)
    if raw.empty:
        raise ValueError(f"No intraday data returned for {symbol}")
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = [c[0] for c in raw.columns]
    raw = raw.rename(columns={"Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"})
    raw = raw[["open", "high", "low", "close", "volume"]]
    raw.index.name = "datetime"
    raw = ensure_datetime_index(raw, timezone)
    raw = validate_ohlcv(raw)
    raw["symbol"] = symbol.upper()
    return raw


def load_ohlcv_csv(path: str | Path, symbol: str | None = None, timezone: str = "America/New_York") -> pd.DataFrame:
    raw = pd.read_csv(path)
    out = ensure_datetime_index(raw, timezone)
    out = validate_ohlcv(out)
    if symbol is None and "symbol" in raw.columns:
        symbol = str(raw["symbol"].dropna().iloc[0]).upper()
    if symbol is not None:
        out["symbol"] = symbol.upper()
    return out


def iter_date_chunks(start_date: str, end_date: str, max_days: int = 7) -> Iterator[tuple[str, str]]:
    start = pd.Timestamp(start_date).normalize()
    end = pd.Timestamp(end_date).normalize()
    current = start
    while current <= end:
        chunk_end = min(current + pd.Timedelta(days=max_days - 1), end)
        yield current.strftime("%Y-%m-%d"), chunk_end.strftime("%Y-%m-%d")
        current = chunk_end + pd.Timedelta(days=1)


def parse_stockdata_intraday_response(payload: dict, symbol: str, timezone: str = "America/New_York", include_extended_hours: bool = False) -> pd.DataFrame:
    rows: list[dict] = []
    for item in payload.get("data", []) or []:
        bar = item.get("data", {})
        if not include_extended_hours and bool(bar.get("is_extended_hours", False)):
            continue
        rows.append(
            {
                "datetime": item.get("date"),
                "open": bar.get("open"),
                "high": bar.get("high"),
                "low": bar.get("low"),
                "close": bar.get("close"),
                "volume": bar.get("volume", 0),
                "symbol": item.get("ticker", symbol).upper(),
            }
        )
    if not rows:
        return pd.DataFrame(columns=[*OHLCV_COLUMNS, "symbol"], index=pd.DatetimeIndex([], name="datetime", tz=timezone))
    out = ensure_datetime_index(pd.DataFrame(rows), timezone)
    out = validate_ohlcv(out)
    out["symbol"] = symbol.upper()
    return out


def download_stockdata_intraday(
    symbol: str,
    start_date: str,
    end_date: str,
    api_token: str | None = None,
    adjusted: bool = True,
    interval: str = "minute",
    chunk_days: int = 7,
    timezone: str = "America/New_York",
    include_extended_hours: bool = False,
) -> pd.DataFrame:
    token = api_token or os.getenv("STOCKDATA_API_TOKEN")
    if not token:
        raise ValueError("Missing STOCKDATA_API_TOKEN environment variable")
    endpoint = "https://api.stockdata.org/v1/data/intraday/adjusted" if adjusted else "https://api.stockdata.org/v1/data/intraday"
    frames: list[pd.DataFrame] = []
    for chunk_start, chunk_end in iter_date_chunks(start_date, end_date, max_days=chunk_days):
        print(f"StockData {symbol.upper()} {chunk_start} to {chunk_end}")
        response = requests.get(
            endpoint,
            params={
                "symbols": symbol.upper(),
                "interval": interval,
                "date_from": chunk_start,
                "date_to": chunk_end,
                "sort": "asc",
                "api_token": token,
            },
            timeout=60,
        )
        if response.status_code != 200:
            message = f"StockData request failed for {symbol} {chunk_start} to {chunk_end}: HTTP {response.status_code} {response.text[:300]}"
            if response.status_code == 402 and "usage_limit_reached" in response.text:
                partial = _concat_stockdata_frames(frames, symbol) if frames else None
                raise StockDataUsageLimitError(message, partial_data=partial)
            raise ValueError(message)
        payload = response.json()
        if payload.get("errors"):
            message = f"StockData returned errors for {symbol} {chunk_start} to {chunk_end}: {payload['errors']}"
            if "usage_limit_reached" in str(payload["errors"]):
                partial = _concat_stockdata_frames(frames, symbol) if frames else None
                raise StockDataUsageLimitError(message, partial_data=partial)
            raise ValueError(message)
        frame = parse_stockdata_intraday_response(payload, symbol=symbol, timezone=timezone, include_extended_hours=include_extended_hours)
        if not frame.empty:
            frames.append(frame)
    if not frames:
        raise ValueError(f"No StockData intraday rows returned for {symbol} from {start_date} to {end_date}")
    return _concat_stockdata_frames(frames, symbol)


def filter_regular_session(df: pd.DataFrame, session_start: str = "09:30", session_end: str = "16:00") -> pd.DataFrame:
    end_ts = pd.Timestamp(session_end)
    end_for_bar_start = (end_ts - pd.Timedelta(minutes=5)).strftime("%H:%M")
    return df.between_time(session_start, end_for_bar_start).copy()


def resample_to_5m(df: pd.DataFrame) -> pd.DataFrame:
    grouped = df[OHLCV_COLUMNS].resample("5min", label="left", closed="left").agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"}
    )
    grouped = grouped.dropna(subset=["open", "high", "low", "close"])
    if "symbol" in df.columns and not df["symbol"].dropna().empty:
        grouped["symbol"] = str(df["symbol"].dropna().iloc[0]).upper()
    return validate_ohlcv(grouped)


def save_processed(df: pd.DataFrame, path: str | Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.reset_index().to_parquet(path, index=False)


def load_processed(path: str | Path, timezone: str = "America/New_York") -> pd.DataFrame:
    raw = pd.read_parquet(path)
    return validate_ohlcv(ensure_datetime_index(raw, timezone))
