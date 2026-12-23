"""Controle qualite des series OHLCV. Chaque controle renvoie un constat chiffre (pas de jugement LLM)."""
from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field

from .corporate_actions import detect_unrecorded_splits

Severity = Literal["info", "warning", "error"]


class QualityIssue(BaseModel):
    check: str
    severity: Severity
    count: int
    detail: str
    examples: list[str] = Field(default_factory=list)


class QualityReport(BaseModel):
    symbol: str
    rows: int
    start: str | None
    end: str | None
    source: str
    issues: list[QualityIssue]
    score: float  # 0..100

    @property
    def ok(self) -> bool:
        return not any(i.severity == "error" for i in self.issues)


REQUIRED = ["open", "high", "low", "close", "volume"]
# Les jours feries d'une bourse font 3 a 4 % des jours ouvres : au-dela de 5 %, il manque vraiment des donnees.
MAX_MISSING = {"B": 0.05}
MAX_CONSECUTIVE_MISSING = 10  # deux semaines d'affilee : un trou, pas des jours feries


def _incomplete_rows(df: pd.DataFrame) -> pd.Series:
    """Lignes avec une valeur absente ou infinie. adj_close compte : c'est lui qui sert aux calculs."""
    cols = REQUIRED + (["adj_close"] if "adj_close" in df else [])
    return pd.Series(~np.isfinite(df[cols].to_numpy(dtype=float)).all(axis=1), index=df.index)


def _longest_run(expected: pd.DatetimeIndex, missing: pd.DatetimeIndex) -> int:
    absent = pd.Series(expected.isin(missing))
    return int(absent.groupby((~absent).cumsum()).sum().max()) if len(absent) else 0


def validate_ohlcv(df: pd.DataFrame, symbol: str, calendar: str = "B", z_outlier: float = 12.0) -> QualityReport:
    issues: list[QualityIssue] = []
    source = str(df["source"].iloc[0]) if "source" in df and len(df) else "UNKNOWN"

    def add(check: str, sev: Severity, mask_or_list, detail: str) -> None:
        if isinstance(mask_or_list, pd.Series):
            idx = list(mask_or_list[mask_or_list].index)
        else:
            idx = list(mask_or_list)
        if idx:
            issues.append(QualityIssue(check=check, severity=sev, count=len(idx), detail=detail,
                                       examples=[str(x) for x in idx[:5]]))

    missing_cols = [c for c in REQUIRED if c not in df.columns]
    if missing_cols:
        issues.append(QualityIssue(check="columns", severity="error", count=len(missing_cols),
                                   detail=f"Colonnes manquantes : {missing_cols}"))
        return QualityReport(symbol=symbol, rows=len(df), start=None, end=None, source=source, issues=issues, score=0.0)

    if not isinstance(df.index, pd.DatetimeIndex):
        issues.append(QualityIssue(check="index_type", severity="error", count=1, detail="Index non temporel"))
    else:
        if df.index.tz is None:
            issues.append(QualityIssue(check="timezone", severity="warning", count=1,
                                       detail="Horodatages sans fuseau : UTC suppose"))
        if not df.index.is_monotonic_increasing:
            issues.append(QualityIssue(check="ordering", severity="error", count=1, detail="Index non trie"))
        add("duplicates", "error", pd.Series(df.index.duplicated(), index=df.index), "Horodatages en double")
        if len(df) > 2:
            expected = (pd.bdate_range if calendar == "B" else pd.date_range)(df.index.min(), df.index.max(), tz=df.index.tz)
            missing = expected.difference(df.index)
            tolerated = len(missing) < MAX_MISSING.get(calendar, 0.02) * len(expected)
            sev: Severity = "warning" if tolerated and _longest_run(expected, missing) <= MAX_CONSECUTIVE_MISSING else "error"
            add("missing_bars", sev, missing, f"Barres manquantes vs calendrier {calendar} "
                f"({len(missing)}/{len(expected)} ; les jours feries expliquent une partie des ecarts)")

    add("nan_values", "error", _incomplete_rows(df), "Valeurs manquantes (NaN) ou infinies")
    is_rate = (df["close"] < 30).all() and (df["volume"] == 0).all()
    if not is_rate:
        add("non_positive_price", "error", (df[["open", "high", "low", "close"]] <= 0).any(axis=1), "Prix <= 0")
    bad_hl = (df["high"] < df[["open", "close"]].max(axis=1) - 1e-9) | (df["low"] > df[["open", "close"]].min(axis=1) + 1e-9)
    add("ohlc_inconsistent", "error", bad_hl, "High < max(Open, Close) ou Low > min(Open, Close)")
    add("negative_volume", "error", df["volume"] < 0, "Volume negatif")

    price = df["adj_close"] if "adj_close" in df else df["close"]
    r = np.log(price).diff() if not is_rate else price.diff()
    med = r.median()
    mad = (r - med).abs().median() * 1.4826
    if mad and np.isfinite(mad):
        z = (r - med).abs() / mad
        add("return_outliers", "warning", z > z_outlier, f"Rendements extremes (|z robuste| > {z_outlier})")
    stale = df["close"].diff().eq(0).rolling(5).sum().ge(5)
    add("stale_prices", "warning", stale, "Prix inchanges 5 jours de suite")
    if not is_rate and "split" in df:
        splits = detect_unrecorded_splits(df)
        if splits:
            issues.append(QualityIssue(check="unrecorded_split", severity="error", count=len(splits),
                                       detail="Saut compatible avec un split non declare",
                                       examples=[s["ts"] for s in splits[:5]]))
    if "adj_close" in df and not is_rate:
        ratio = (df["adj_close"] / df["close"]).diff().abs()
        changes = int((ratio > 1e-9).sum())
        issues.append(QualityIssue(check="corporate_actions", severity="info", count=changes,
                                   detail="Jours ou le facteur d'ajustement change (dividendes/splits)"))

    penalty = sum({"error": 25, "warning": 5, "info": 0}[i.severity] for i in issues)
    return QualityReport(
        symbol=symbol, rows=len(df), start=str(df.index.min()) if len(df) else None,
        end=str(df.index.max()) if len(df) else None, source=source, issues=issues, score=float(max(0, 100 - penalty)),
    )


def clean_ohlcv(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Nettoyage conservateur : tri, suppression des doublons (on garde la derniere valeur), UTC.

    On ne comble PAS les trous par interpolation (cela inventerait des prix) ; on documente les actions.
    """
    actions: list[str] = []
    out = df.copy()
    if out.index.tz is None:
        out.index = out.index.tz_localize("UTC")
        actions.append("index localise en UTC")
    if not out.index.is_monotonic_increasing:
        out = out.sort_index()
        actions.append("tri chronologique")
    dup = out.index.duplicated(keep="last")
    if dup.any():
        out = out[~dup]
        actions.append(f"{int(dup.sum())} doublons supprimes (derniere valeur conservee)")
    nan_rows = _incomplete_rows(out)
    if nan_rows.any():
        out = out[~nan_rows]
        actions.append(f"{int(nan_rows.sum())} lignes avec NaN supprimees")
    return out, actions
