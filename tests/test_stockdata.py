import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from orb_replicator.data import iter_date_chunks, parse_stockdata_intraday_response


def test_iter_date_chunks_uses_max_days():
    chunks = list(iter_date_chunks("2024-01-01", "2024-01-10", max_days=7))
    assert chunks == [("2024-01-01", "2024-01-07"), ("2024-01-08", "2024-01-10")]


def test_parse_stockdata_intraday_response_filters_extended_hours():
    payload = {
        "data": [
            {
                "date": "2024-01-02T14:30:00.000Z",
                "ticker": "QQQ",
                "data": {"open": 100, "high": 101, "low": 99, "close": 100.5, "volume": 1000, "is_extended_hours": False},
            },
            {
                "date": "2024-01-02T13:00:00.000Z",
                "ticker": "QQQ",
                "data": {"open": 98, "high": 99, "low": 97, "close": 98.5, "volume": 100, "is_extended_hours": True},
            },
        ]
    }
    df = parse_stockdata_intraday_response(payload, "QQQ")
    assert len(df) == 1
    assert df.iloc[0]["open"] == 100
    assert df.index[0].tz is not None
