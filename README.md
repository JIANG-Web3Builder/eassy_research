# ORB Day Trading Paper Replication

This project implements an approximate replication framework for the SSRN paper `Can Day Trading Really Be Profitable? Evidence of Sustainable Long-term Profits from Opening Range Breakout (ORB) Day Trading Strategy vs. Benchmark in the US Stock Market`.

The paper tests a 5-minute Opening Range Breakout strategy on `QQQ` and `TQQQ` from 2016-01-01 to 2023-02-17. This project extends the configurable sample through 2026-05-01 when StockData.org intraday data is available. The original paper used Interactive Brokers aggregated intraday data, so vendor differences should be considered when comparing results.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Configure API tokens

Do not hardcode API tokens in source files. Set them as environment variables:

```powershell
$env:STOCKDATA_API_TOKEN="your_stockdata_token_here"
$env:TUSHARE_TOKEN="your_tushare_token_here"
```

`STOCKDATA_API_TOKEN` is used for US-listed `QQQ`/`TQQQ` intraday bars. `TUSHARE_TOKEN` is useful for A-share research but is not the primary source for this US ETF ORB replication.

## Run full StockData replication to 2026-05-01

```powershell
python scripts\run_stockdata_full.py
```

The script downloads StockData 1-minute intraday bars in 7-day chunks, caches them under `data/raw/`, resamples to 5-minute bars, runs ORB for `QQQ` and `TQQQ`, and writes outputs to `reports/`:

- `stockdata_metrics_full.csv`
- `stockdata_report_full.md`
- `stockdata_equity_curves_full.png`
- `stockdata_trades_QQQ.csv`, `stockdata_trades_TQQQ.csv`

Use `--refresh` to force re-download and `--unadjusted` to use the unadjusted StockData endpoint.

If the adjusted endpoint is not included in the current StockData subscription, the script automatically falls back to the unadjusted endpoint. If StockData returns `usage_limit_reached`, already downloaded chunks are saved as partial CSVs and the report marks the sample as partial. If the quota is exhausted before any chunk is returned, wait for the quota to reset and run the command again.

## Run recent free-data replication

```powershell
python scripts\run_recent_free_data.py --period 60d --interval 5m
```

Outputs are written to `reports/`:

- `metrics_recent_free_data.csv`
- `report_recent_free_data.md`
- `equity_curves_recent_free_data.png`
- `daily_pnl_r_QQQ.png`, `daily_pnl_r_TQQQ.png`
- `trades_QQQ.csv`, `trades_TQQQ.csv`

This mode validates the strategy mechanics and recent-window赚钱效应. It is not a full 2016-2023 paper replication because free Yahoo intraday history is limited.

If Yahoo/yfinance rate-limits the request, the script will still write `reports/report_recent_free_data.md` with the download status. Retry later or use the CSV workflow below.

## Run offline smoke test

```powershell
python scripts\run_synthetic_smoke.py
```

This creates deterministic synthetic intraday bars and verifies the complete backtest, metrics, plotting, and report-output pipeline without network access. Synthetic results are only a software validation, not evidence of market profitability.

## Run from local historical CSV

```powershell
python scripts\run_from_csv.py --qqq data\raw\QQQ_5m.csv --tqqq data\raw\TQQQ_5m.csv --input-interval 5m
```

CSV format:

```text
datetime,open,high,low,close,volume,symbol
2016-01-04 09:30:00-05:00,100,101,99,100.5,123456,QQQ
```

Required columns are `datetime`, `open`, `high`, `low`, `close`, and `volume`. The `symbol` column is optional if supplied through the command-line argument. One-minute files can be passed with `--input-interval 1m`; they will be resampled into 5-minute bars.

## Strategy assumptions

- Enter long if the first 5-minute candle closes above its open.
- Enter short if the first 5-minute candle closes below its open.
- No trade on a doji first candle.
- Entry is the open of the second 5-minute candle.
- Long stop is the first candle low; short stop is the first candle high.
- Default target is `10R`; otherwise exit at end-of-day.
- Starting capital is `$25,000`.
- Risk budget is `1%` of current equity.
- Maximum leverage is `4x`.
- Commission is `$0.0005/share` per side.
- Slippage defaults to zero to match the paper and is configurable.
- If stop and target are both touched inside the same 5-minute bar, the conservative assumption is stop first.

## Full replication data sources

To compare directly with the paper's 2016-2023 results, import full intraday `QQQ` and `TQQQ` data from a source such as IBKR export, Polygon, FirstRateData, Tiingo, Alpaca, or another vendor. The framework is designed so the backtest engine does not need to change when the data source improves.

## Directory placeholders

Files named `.gitkeep` are empty placeholder files. Git does not track empty directories, so these files preserve folders such as `data/raw/`, `data/processed/`, `reports/`, and `notebooks/` in the repository.

## Tests

```powershell
pytest
```
