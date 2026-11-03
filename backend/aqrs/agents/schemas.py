"""Sorties structurees attendues des LLM (validees par Pydantic). Les LLM ne fournissent jamais de chiffres
de resultat : seulement des choix parmi des options testables et des commentaires."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

TestableStrategy = Literal["ts_momentum", "cs_momentum", "ma_crossover", "mean_reversion_z", "rsi_reversion",
                           "pairs_trading", "inverse_vol", "equal_weight"]


class HypothesisSpec(BaseModel):
    title: str = Field(description="titre court de l'etude")
    hypothesis: str = Field(description="hypothese testable, une phrase")
    null_hypothesis: str = Field(description="hypothese nulle H0")
    strategy: TestableStrategy = Field(description="strategie du registre qui teste l'hypothese")
    rationale: str = Field(description="justification economique en 2 phrases maximum")
    success_criterion: str = Field(description="critere chiffre de succes, ex. Sharpe OOS > 0,5 apres couts")


class Commentary(BaseModel):
    summary: str = Field(description="synthese en 3 phrases maximum, sans inventer de chiffres")
    caveats: list[str] = Field(description="2 a 4 limites ou reserves")
    next_steps: list[str] = Field(description="1 a 3 pistes de recherche")


class RiskOpinion(BaseModel):
    opinion: str = Field(description="avis consultatif du risk manager en 2 phrases")
    main_risks: list[str] = Field(description="principaux risques identifies (2 a 4)")


class MacroView(BaseModel):
    regime_reading: str = Field(description="lecture du regime macro en 2 phrases, sans inventer de chiffres")
    watch_list: list[str] = Field(description="indicateurs a surveiller (2 a 4)")
