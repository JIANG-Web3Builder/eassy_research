from __future__ import annotations

import numpy as np
import pandas as pd
try:
    import statsmodels.api as sm
except ImportError:
    sm = None


def max_drawdown(equity: pd.Series) -> float:
    if equity.empty:
        return np.nan
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0
    return float(drawdown.min())


def performance_summary(equity_curve: pd.DataFrame, annualization_days: int = 252) -> dict[str, float]:
    if equity_curve.empty or "equity" not in equity_curve:
        return {"total_return": np.nan, "yearly_return": np.nan, "volatility": np.nan, "sharpe": np.nan, "max_drawdown": np.nan}
    equity = equity_curve["equity"].dropna()
    returns = equity_curve.get("daily_return", equity.pct_change()).dropna()
    if "equity_start" in equity_curve and not equity_curve["equity_start"].dropna().empty:
        initial_equity = float(equity_curve["equity_start"].dropna().iloc[0])
    else:
        initial_equity = float(equity.iloc[0])
    total_return = equity.iloc[-1] / initial_equity - 1.0
    years = max(len(equity) / annualization_days, 1 / annualization_days)
    yearly_return = (1.0 + total_return) ** (1.0 / years) - 1.0 if total_return > -1 else -1.0
    volatility = returns.std(ddof=1) * np.sqrt(annualization_days) if len(returns) > 1 else np.nan
    sharpe = returns.mean() / returns.std(ddof=1) * np.sqrt(annualization_days) if len(returns) > 1 and returns.std(ddof=1) != 0 else np.nan
    return {
        "total_return": float(total_return),
        "yearly_return": float(yearly_return),
        "volatility": float(volatility),
        "sharpe": float(sharpe),
        "max_drawdown": max_drawdown(equity),
    }


def trade_summary(trades: pd.DataFrame) -> dict[str, float]:
    if trades.empty:
        return {"trades": 0, "win_rate": np.nan, "avg_pnl_r": np.nan, "long_share": np.nan, "leverage_capped_share": np.nan}
    return {
        "trades": int(len(trades)),
        "win_rate": float((trades["net_pnl"] > 0).mean()),
        "avg_pnl_r": float(trades["pnl_r"].mean()),
        "long_share": float((trades["direction"] == "long").mean()),
        "leverage_capped_share": float(trades["leverage_capped"].mean()),
    }


def alpha_beta(strategy_returns: pd.Series, benchmark_returns: pd.Series, annualization_days: int = 252) -> dict[str, float]:
    aligned = pd.concat([strategy_returns, benchmark_returns], axis=1, join="inner").dropna()
    aligned.columns = ["strategy", "benchmark"]
    if len(aligned) < 3:
        return {"annualized_alpha": np.nan, "beta": np.nan, "alpha_pvalue": np.nan, "r_squared": np.nan}
    if sm is None:
        return {"annualized_alpha": np.nan, "beta": np.nan, "alpha_pvalue": np.nan, "r_squared": np.nan}
    x = sm.add_constant(aligned["benchmark"])
    model = sm.OLS(aligned["strategy"], x).fit()
    daily_alpha = model.params["const"]
    return {
        "annualized_alpha": float(daily_alpha * annualization_days),
        "beta": float(model.params["benchmark"]),
        "alpha_pvalue": float(model.pvalues["const"]),
        "r_squared": float(model.rsquared),
    }


def format_percent(value: float) -> str:
    if pd.isna(value):
        return "NA"
    return f"{value * 100:.2f}%"
