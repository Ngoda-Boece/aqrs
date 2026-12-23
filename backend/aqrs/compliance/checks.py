"""Controles de conformite et d'audit scientifique d'une experience.

Chaque controle renvoie un verdict chiffre et reproductible :
  * look-ahead : test de troncature (le signal en t change-t-il si on retire les donnees > t ?)
                 + correlation suspecte entre poids et rendements futurs non accessibles ;
  * survivorship : l'univers contient-il des titres radies / est-il filtre sur les survivants ?
  * leakage ML : chevauchement des index train/test, embargo respecte ;
  * couts : un backtest sans frais est signale ; part des couts dans la performance ;
  * reproductibilite : nouvelle execution avec la meme graine -> meme empreinte de resultat ;
  * surapprentissage : ecart Sharpe in-sample / out-of-sample, Deflated Sharpe Ratio.
"""
from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd
from pydantic import BaseModel

from ..backtest.engine import BacktestConfig


class ComplianceCheck(BaseModel):
    check: str
    passed: bool
    severity: str  # info | warning | blocking
    detail: str
    value: float | None = None


class ComplianceReport(BaseModel):
    checks: list[ComplianceCheck]

    @property
    def blocking(self) -> list[ComplianceCheck]:
        return [c for c in self.checks if not c.passed and c.severity == "blocking"]

    @property
    def passed(self) -> bool:
        return not self.blocking

    def as_dict(self) -> dict:
        return {"passed": self.passed, "checks": [c.model_dump() for c in self.checks],
                "blocking": [c.check for c in self.blocking]}


def truncation_lookahead_test(signal_fn: Callable[[pd.DataFrame], pd.DataFrame], prices: pd.DataFrame,
                              n_points: int = 6, seed: int = 0, tol: float = 1e-9) -> ComplianceCheck:
    """Calcule le signal sur l'historique complet puis sur des historiques tronques a des dates t.
    Un signal causal donne la meme valeur en t dans les deux cas. Sinon, il lit le futur."""
    rng = np.random.default_rng(seed)
    full = signal_fn(prices)
    T = len(prices)
    cuts = sorted(rng.integers(int(T * 0.3), T - 5, n_points))
    worst = 0.0
    for c in cuts:
        trunc = signal_fn(prices.iloc[: c + 1])
        a = full.iloc[c].fillna(0).to_numpy(dtype=float)
        b = trunc.iloc[c].reindex(full.columns).fillna(0).to_numpy(dtype=float)
        worst = max(worst, float(np.abs(a - b).max()))
    ok = worst <= tol
    return ComplianceCheck(check="lookahead_truncation", passed=ok, severity="blocking", value=worst,
                           detail=("Signal identique avec ou sans donnees futures (causal)." if ok else
                                   f"Le signal en t change quand on retire les donnees posterieures (ecart max {worst:.4g}) : "
                                   "il utilise le futur."))


def future_correlation_test(weights: pd.DataFrame, prices: pd.DataFrame, config: BacktestConfig,
                            threshold: float = 0.25) -> ComplianceCheck:
    """Correlation (coefficient d'information, IC) entre le poids decide en t et les rendements futurs
    de t+lag (realise avant l'execution, donc inaccessible) et t+lag+1 (premier rendement encaisse).
    Un signal journalier honnete a un IC de l'ordre de 0,01 a 0,05 ; au-dela de `threshold`, la
    strategie "connait" vraisemblablement le futur."""
    lag = config.execution_lag
    rets = prices.pct_change(fill_method=None)
    w = weights.reindex_like(rets)
    corrs = {}
    for h in (lag, lag + 1):
        fwd = rets.shift(-h)
        d = pd.concat([w.stack().rename("w"), fwd.stack().rename("r")], axis=1).dropna()
        corrs[h] = float(d["w"].corr(d["r"])) if len(d) > 50 and d["w"].std() > 0 else 0.0
    worst_h = max(corrs, key=lambda h: abs(corrs[h]))
    corr = corrs[worst_h]
    ok = abs(corr) < threshold
    return ComplianceCheck(check="lookahead_future_correlation", passed=ok, severity="blocking", value=corr,
                           detail=f"IC poids(t) / rendement(t+{worst_h}) = {corr:.3f} (seuil d'invraisemblance {threshold}).")


def survivorship_check(universe: list[str], delisted_known: list[str], selection: str = "universe") -> ComplianceCheck:
    """Si la source connait des titres radies sur la periode et qu'aucun n'est dans l'univers teste -> biais probable.

    selection = "explicit" : l'univers est un petit ensemble choisi a la main (ex. une paire). Le biais du survivant
    ne s'applique pas tel quel, mais un biais de SELECTION est possible (avoir choisi la paire en connaissant l'issue).
    """
    if selection == "explicit":
        return ComplianceCheck(check="survivorship", passed=False, severity="warning",
                               detail="Univers choisi explicitement (" + ", ".join(universe) + ") : verifier que ce choix "
                                      "aurait pu etre fait a la date de debut (biais de selection).")
    if not delisted_known:
        return ComplianceCheck(check="survivorship", passed=True, severity="warning",
                               detail="Aucune information de radiation dans la source : biais du survivant NON verifiable "
                                      "(cas des sources gratuites comme Yahoo).")
    included = [s for s in delisted_known if s in universe]
    ok = len(included) == len(delisted_known)
    return ComplianceCheck(check="survivorship", passed=ok, severity="blocking" if not ok else "info",
                           value=float(len(included)),
                           detail=(f"Titres radies inclus : {included}." if ok else
                                   f"Titres radies EXCLUS de l'univers : {sorted(set(delisted_known) - set(included))}. "
                                   "Le backtest ne voit que les survivants."))


def leakage_check(train_index: pd.Index, test_index: pd.Index, embargo: int = 0, label_horizon: int = 1,
                  full_index: pd.Index | None = None) -> ComplianceCheck:
    """`full_index` (toutes les dates du jeu de donnees) permet de mesurer l'ecart reel entre entrainement et test.
    Sans lui, seul le chevauchement direct est verifie."""
    overlap = train_index.intersection(test_index)
    if len(overlap):
        return ComplianceCheck(check="ml_leakage", passed=False, severity="blocking", value=float(len(overlap)),
                               detail=f"{len(overlap)} dates communes entre entrainement et test.")
    if not len(train_index) or not len(test_index):
        return ComplianceCheck(check="ml_leakage", passed=False, severity="blocking",
                               detail="Entrainement ou test vide : absence de fuite non demontrable.")
    if train_index.max() >= test_index.min():
        return ComplianceCheck(check="ml_leakage", passed=False, severity="blocking", value=0.0,
                               detail="Des donnees d'entrainement sont posterieures au debut du test.")
    announced = f"Purge/embargo annonces : {embargo} barres, horizon des labels {label_horizon}."
    if full_index is None:
        return ComplianceCheck(check="ml_leakage", passed=True, severity="blocking",
                               detail=f"Pas de chevauchement train/test ; ecart reel non mesure. {announced}")
    gap = int(((full_index > train_index.max()) & (full_index < test_index.min())).sum())
    # Le dernier label d'entrainement couvre les `label_horizon` barres suivantes : elles doivent etre purgees.
    ok = gap >= label_horizon
    detail = ("Pas de chevauchement train/test." if ok else
              "Les derniers labels d'entrainement contiennent des rendements de la periode de test.")
    return ComplianceCheck(check="ml_leakage", passed=ok, severity="blocking", value=float(gap),
                           detail=f"{detail} Ecart mesure : {gap} barres. {announced}")


def cost_check(config: BacktestConfig, gross: pd.Series, net: pd.Series) -> ComplianceCheck:
    rate = config.costs.rate()
    if rate == 0:
        return ComplianceCheck(check="transaction_costs", passed=False, severity="warning", value=0.0,
                               detail="Backtest SANS couts de transaction : performance surestimee.")
    drag = float((gross - net).sum() / max(len(net), 1) * 252)
    return ComplianceCheck(check="transaction_costs", passed=True, severity="info", value=drag,
                           detail=f"Couts modelises : {rate * 1e4:.1f} pb par transaction ; cout annuel moyen {drag:.2%}.")


def overfitting_check(is_sharpe: float | None, oos_sharpe: float | None, dsr: float | None = None,
                      max_degradation: float = 1.0) -> ComplianceCheck:
    if is_sharpe is None or oos_sharpe is None:
        return ComplianceCheck(check="overfitting", passed=False, severity="warning", detail="Sharpe IS/OOS indisponible.")
    deg = is_sharpe - oos_sharpe
    ok = deg <= max_degradation and (dsr is None or dsr >= 0.5)
    det = f"Sharpe IS {is_sharpe:.2f} -> OOS {oos_sharpe:.2f} (degradation {deg:.2f})"
    if dsr is not None:
        det += f", Deflated Sharpe {dsr:.2f}"
    return ComplianceCheck(check="overfitting", passed=ok, severity="warning", value=deg, detail=det + ".")


def suspicious_performance_check(oos_sharpe: float | None, threshold: float = 4.0) -> ComplianceCheck:
    ok = oos_sharpe is None or oos_sharpe < threshold
    return ComplianceCheck(check="too_good_to_be_true", passed=ok, severity="blocking", value=oos_sharpe,
                           detail=("Sharpe plausible." if ok else
                                   f"Sharpe hors echantillon de {oos_sharpe:.1f} : quasi impossible sur des donnees "
                                   "journalieres apres couts -> erreur ou biais tres probable."))


def reproducibility_check(hash_a: str, hash_b: str) -> ComplianceCheck:
    ok = hash_a == hash_b
    return ComplianceCheck(check="reproducibility", passed=ok, severity="blocking",
                           detail=("Deuxieme execution identique (empreinte " + hash_a[:12] + ")." if ok else
                                   f"Resultats differents entre deux executions ({hash_a[:12]} vs {hash_b[:12]})."))


def data_quality_check(quality_scores: dict[str, float], min_score: float = 70) -> ComplianceCheck:
    bad = {k: v for k, v in quality_scores.items() if v < min_score}
    return ComplianceCheck(check="data_quality", passed=not bad, severity="blocking",
                           value=float(min(quality_scores.values())) if quality_scores else None,
                           detail=("Qualite des donnees suffisante." if not bad else f"Donnees insuffisantes : {bad}"))
