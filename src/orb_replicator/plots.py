from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd


def plot_equity_curves(curves: dict[str, pd.DataFrame], output_path: str | Path, title: str) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 6))
    for name, curve in curves.items():
        if curve.empty:
            continue
        ax.plot(curve.index, curve["equity"], label=name)
    ax.set_title(title)
    ax.set_ylabel("Portfolio value ($)")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_daily_pnl_r(trades: pd.DataFrame, output_path: str | Path, title: str) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    if not trades.empty:
        colors = ["#2ca02c" if x >= 0 else "#d62728" for x in trades["pnl_r"]]
        ax.bar(trades["date"], trades["pnl_r"], color=colors, width=1.0)
    ax.set_title(title)
    ax.set_ylabel("PnL in R")
    ax.grid(True, axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_drawdown(curve: pd.DataFrame, output_path: str | Path, title: str) -> None:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(12, 4))
    if not curve.empty:
        dd = curve["equity"] / curve["equity"].cummax() - 1.0
        ax.fill_between(dd.index, dd.values, 0, color="#d62728", alpha=0.35)
    ax.set_title(title)
    ax.set_ylabel("Drawdown")
    ax.grid(True, alpha=0.3)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
