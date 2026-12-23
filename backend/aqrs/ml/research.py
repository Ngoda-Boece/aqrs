"""Experience ML complete : walk-forward purge, metriques, detection du surapprentissage, importance,
derive, et conversion des predictions en strategie testee dans le moteur de backtest (avec couts)."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats as sps
from sklearn.inspection import permutation_importance
from sklearn.metrics import accuracy_score, log_loss, roc_auc_score

from ..backtest import metrics as M
from ..backtest.engine import BacktestConfig, run_backtest
from ..compliance.checks import leakage_check
from .features import dataset
from .models import TorchLSTM, make_model
from .validation import walk_forward_splits


def _scores(y: np.ndarray, p: np.ndarray, fwd: np.ndarray | None = None) -> dict:
    out = {"accuracy": float(accuracy_score(y, p > 0.5)), "base_rate": float(y.mean())}
    try:
        out["auc"] = float(roc_auc_score(y, p))
    except ValueError:
        out["auc"] = None
    out["log_loss"] = float(log_loss(y, np.clip(p, 1e-6, 1 - 1e-6), labels=[0, 1]))
    if fwd is not None:
        out["ic_spearman"] = float(sps.spearmanr(p, fwd).statistic)
    return out


def psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index : sum (a - e) ln(a / e) sur des quantiles de la distribution de reference.
    Regle usuelle : < 0,1 stable ; 0,1-0,25 derive moderee ; > 0,25 derive forte."""
    e = expected[~np.isnan(expected)]
    a = actual[~np.isnan(actual)]
    qs = np.unique(np.quantile(e, np.linspace(0, 1, bins + 1)))
    if len(qs) < 3:
        return 0.0
    qs[0], qs[-1] = -np.inf, np.inf
    pe = np.histogram(e, qs)[0] / len(e)
    pa = np.histogram(a, qs)[0] / len(a)
    pe, pa = np.clip(pe, 1e-4, None), np.clip(pa, 1e-4, None)
    return float(np.sum((pa - pe) * np.log(pa / pe)))


def drift_report(X_ref: pd.DataFrame, X_new: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for c in X_ref.columns:
        ks = sps.ks_2samp(X_ref[c].dropna(), X_new[c].dropna())
        v = psi(X_ref[c].to_numpy(), X_new[c].to_numpy())
        rows.append({"feature": c, "psi": v, "ks_stat": float(ks.statistic), "ks_p": float(ks.pvalue),
                     "status": "forte" if v > 0.25 else "moderee" if v > 0.1 else "stable"})
    return pd.DataFrame(rows).set_index("feature").sort_values("psi", ascending=False)


def run_ml_experiment(df: pd.DataFrame, model_name: str, horizon: int = 5, n_splits: int = 5, market: pd.Series | None = None,
                      seed: int = 0, threshold: float = 0.55, cost_config: BacktestConfig | None = None,
                      model_params: dict | None = None) -> dict:
    X, y, _ = dataset(df, horizon, market)
    c = df["adj_close"] if "adj_close" in df else df["close"]
    fwd = np.log(c.shift(-(1 + horizon)) / c.shift(-1)).reindex(X.index)
    oos_prob = pd.Series(np.nan, index=X.index)
    folds, leak_checks, importances = [], [], []
    for k, fold in enumerate(walk_forward_splits(X.index, n_splits=n_splits, label_horizon=horizon, embargo=horizon)):
        leak = leakage_check(fold.train_idx, fold.test_idx, embargo=horizon, label_horizon=horizon, full_index=X.index)
        leak_checks.append(leak.model_dump())
        model = make_model(model_name, seed=seed, **(model_params or {}))
        Xtr, ytr = X.loc[fold.train_idx], y.loc[fold.train_idx]
        Xte, yte = X.loc[fold.test_idx], y.loc[fold.test_idx]
        model.fit(Xtr.to_numpy(), ytr.to_numpy())
        if isinstance(model, TorchLSTM):
            # contexte de sequence = features juste avant le test (connues a ce moment-la)
            pos = X.index.get_loc(fold.test_idx[0])
            ctx = X.iloc[max(0, pos - model.seq_len + 1): pos].to_numpy(dtype=np.float32)
            ctx = (ctx - model.mu_) / model.sd_
            p_te = model.predict_proba(Xte.to_numpy(), context=ctx)[:, 1]
        else:
            p_te = model.predict_proba(Xte.to_numpy())[:, 1]
        p_tr = model.predict_proba(Xtr.to_numpy())[:, 1]
        oos_prob.loc[fold.test_idx] = p_te
        tr_s, te_s = _scores(ytr.to_numpy(), p_tr), _scores(yte.to_numpy(), p_te, fwd.loc[fold.test_idx].to_numpy())
        folds.append({"fold": k, "train": [str(fold.train_idx[0].date()), str(fold.train_idx[-1].date())],
                      "test": [str(fold.test_idx[0].date()), str(fold.test_idx[-1].date())], "train_scores": tr_s,
                      "test_scores": te_s})
        if k == 0 and model_name in ("random_forest", "xgboost", "lightgbm", "gradient_boosting", "logistic"):
            pi = permutation_importance(model, Xte.to_numpy(), yte.to_numpy(), n_repeats=5, random_state=seed,
                                        scoring="roc_auc", n_jobs=1)
            importances.append(pd.Series(pi.importances_mean, index=X.columns))
    mask = oos_prob.notna()
    oos = _scores(y[mask].to_numpy(), oos_prob[mask].to_numpy(), fwd[mask].to_numpy())
    train_auc = np.nanmean([f["train_scores"]["auc"] or np.nan for f in folds])
    test_auc = np.nanmean([f["test_scores"]["auc"] or np.nan for f in folds])
    overfit = {"train_auc_mean": float(train_auc), "test_auc_mean": float(test_auc), "gap": float(train_auc - test_auc),
               "flag": bool(train_auc - test_auc > 0.1)}

    # Strategie : long si proba > seuil, sinon cash. Poids decide en t, execute en t+1 par le moteur.
    sig = (oos_prob > threshold).astype(float).where(mask)
    prices = c.to_frame("asset")
    w = sig.reindex(prices.index).to_frame("asset")
    bt = run_backtest(prices, w, cost_config or BacktestConfig())
    first = oos_prob[mask].index[0]
    strat_r = bt.returns.loc[first:]
    bh_r = c.pct_change().loc[first:]
    importance = (pd.concat(importances, axis=1).mean(axis=1).sort_values(ascending=False).to_dict() if importances else {})
    split = len(X) // 2
    drift = drift_report(X.iloc[:split], X.iloc[-252:])
    return {"model": model_name, "horizon": horizon, "n_features": X.shape[1], "n_obs": len(X), "folds": folds,
            "oos_scores": oos, "overfitting": overfit, "leakage_checks": leak_checks,
            "strategy_metrics": M.summary(strat_r, bh_r), "buy_hold_metrics": M.summary(bh_r),
            "feature_importance": importance, "drift": drift.reset_index().to_dict(orient="records"),
            "oos_probability": oos_prob, "strategy_returns": strat_r}
