"""Figures for the report."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

plt.rcParams.update({
    "figure.dpi": 140,
    "savefig.bbox": "tight",
    "font.size": 9,
    "axes.grid": True,
    "grid.alpha": 0.25,
})


def _save(fig, out: str | Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)
    plt.close(fig)
    return out


def parity(y_true, y_pred, label: str, out: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(4, 4))
    ax.scatter(y_true, y_pred, s=9, alpha=0.5, edgecolor="none")
    lo = float(min(np.min(y_true), np.min(y_pred)))
    hi = float(max(np.max(y_true), np.max(y_pred)))
    ax.plot([lo, hi], [lo, hi], "k--", lw=1)
    r2 = 1 - np.sum((np.asarray(y_true) - np.asarray(y_pred)) ** 2) / np.sum(
        (np.asarray(y_true) - np.mean(y_true)) ** 2
    )
    ax.set_xlabel(f"Aspen {label}")
    ax.set_ylabel(f"Surrogate {label}")
    ax.set_title(f"{label}  (R2 = {r2:.4f})")
    return _save(fig, out)


def pareto(front: pd.DataFrame, out: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(5.2, 4))
    sc = ax.scatter(
        front["tac"] / 1e6, front["ms_purity"],
        c=front.get("conversion", front["ms_purity"]),
        cmap="viridis", s=26, edgecolor="k", linewidth=0.3,
    )
    fig.colorbar(sc, ax=ax, label="SA conversion")
    ax.set_xlabel("Total annualised cost (million USD/yr)")
    ax.set_ylabel("MS purity (mole fraction)")
    ax.set_title("Surrogate Pareto front")
    return _save(fig, out)


def importance(series: pd.Series, title: str, out: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(5, 3.4))
    series.sort_values().plot.barh(ax=ax, color="#3b6ea5")
    ax.set_xlabel("Mean |SHAP value|")
    ax.set_title(title)
    return _save(fig, out)


def feasibility_map(df: pd.DataFrame, x: str, y: str, out: str | Path) -> Path:
    fig, ax = plt.subplots(figsize=(4.6, 3.8))
    ok = df["converged"].astype(bool)
    ax.scatter(df.loc[~ok, x], df.loc[~ok, y], s=9, c="#c44", alpha=0.5,
               label="failed", edgecolor="none")
    ax.scatter(df.loc[ok, x], df.loc[ok, y], s=9, c="#2a7", alpha=0.6,
               label="converged", edgecolor="none")
    ax.set_xlabel(x)
    ax.set_ylabel(y)
    ax.legend(frameon=False, fontsize=8)
    ax.set_title("Convergence across the design space")
    return _save(fig, out)
