"""Detection de regimes de marche : HMM gaussien (hmmlearn) et regle simple de volatilite.

Attention : un HMM ajuste sur toute la serie utilise le futur pour etiqueter le passe (lissage).
Pour un usage en backtest, utiliser `filtered_regimes` (ajustement sur une fenetre passee + filtrage avant).
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd


def _fit_hmm(X: np.ndarray, n_states: int, seed: int):
    from hmmlearn.hmm import GaussianHMM

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        model = GaussianHMM(n_components=n_states, covariance_type="full", n_iter=200, random_state=seed)
        model.fit(X)
    return model


def _features(returns: pd.Series) -> pd.DataFrame:
    r = returns.dropna()
    return pd.DataFrame({"r": r, "absr": r.abs().rolling(5).mean()}).dropna()


def hmm_regimes(returns: pd.Series, n_states: int = 2, seed: int = 0) -> dict:
    """Ajuste un HMM sur (rendement, |rendement| moyen 5j). Etats ordonnes par volatilite croissante."""
    F = _features(returns)
    model = _fit_hmm(F.to_numpy(), n_states, seed)
    states = model.predict(F.to_numpy())
    vol = [float(F["r"][states == k].std() * np.sqrt(252)) if (states == k).any() else np.nan for k in range(n_states)]
    order = np.argsort(vol)
    remap = {old: new for new, old in enumerate(order)}
    labels = pd.Series([remap[s] for s in states], index=F.index, name="regime")
    trans = model.transmat_[np.ix_(order, order)]
    stats = []
    for k in range(n_states):
        rk = F["r"][labels == k]
        stats.append({"state": k, "share": float((labels == k).mean()), "ann_return": float(rk.mean() * 252),
                      "ann_vol": float(rk.std() * np.sqrt(252)),
                      "expected_duration_days": float(1 / (1 - trans[k, k])) if trans[k, k] < 1 else float("inf")})
    return {"labels": labels, "transition_matrix": trans.tolist(), "states": stats, "method": "GaussianHMM (lisse)"}


def filtered_regimes(returns: pd.Series, n_states: int = 2, train_window: int = 756, refit_every: int = 63,
                     seed: int = 0) -> pd.Series:
    """Regime estime en t avec uniquement les donnees <= t (re-ajustement periodique, prediction de l'etat courant)."""
    F = _features(returns)
    X = F.to_numpy()
    out = pd.Series(np.nan, index=F.index, name="regime_filtered")
    model, order = None, None
    for t in range(train_window, len(F)):
        if model is None or (t - train_window) % refit_every == 0:
            model = _fit_hmm(X[t - train_window: t], n_states, seed)
            vols = np.sqrt([model.covars_[k][0, 0] for k in range(n_states)])
            order = {old: new for new, old in enumerate(np.argsort(vols))}
        # Etat le plus probable a la derniere date de la fenetre glissante (filtrage, pas de lissage futur).
        window = X[max(0, t - 120): t + 1]
        post = model.predict_proba(window)[-1]
        out.iloc[t] = order[int(np.argmax(post))]
    return out


def volatility_regime(returns: pd.Series, window: int = 21, lookback: int = 252, quantile: float = 0.8) -> pd.Series:
    """Regle simple et causale : stress si la vol realisee depasse son quantile 80 % des 252 derniers jours."""
    vol = returns.rolling(window).std()
    thr = vol.rolling(lookback, min_periods=lookback // 2).quantile(quantile)
    return (vol > thr).astype(float).where(thr.notna()).rename("regime_vol")


def regime_accuracy(estimated: pd.Series, truth: pd.Series) -> dict:
    d = pd.concat([estimated.rename("e"), truth.rename("t")], axis=1).dropna()
    acc = float((d["e"] == d["t"]).mean())
    tp = float(((d["e"] == 1) & (d["t"] == 1)).sum())
    return {"accuracy": acc, "precision_stress": tp / max(1.0, float((d["e"] == 1).sum())),
            "recall_stress": tp / max(1.0, float((d["t"] == 1).sum())), "n": int(len(d))}
