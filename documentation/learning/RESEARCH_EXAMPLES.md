# Études de cas pédagogiques

> Toutes ces études portent sur des **données synthétiques** (graine 42, 2015-2024). Les chiffres viennent de la
> démonstration (`uv run aqrs demo`, fichiers `demo/outputs/` et rapports `reports/EXP-*.html`) et se reproduisent à
> l'identique (empreinte globale `b5b37527…`, vérifiée deux fois : sous PostgreSQL/Timescale et sous SQLite).
> Ils illustrent **la méthode** ; ils ne disent rien des marchés réels.

Paramètres communs : in-sample 2015-2020, out-of-sample 2021-2024 ; coûts de 1 pb de commission + 2 pb de spread
(on en paie la moitié) + 1 pb de glissement par transaction ; exécution à la clôture du lendemain du signal ;
univers de 14 actifs incluant le titre radié SYN_DLST.

---

## Étude 1 — Le momentum en série temporelle est-il rentable après coûts ?

**Question.** Un actif qui a monté sur les 12 derniers mois (en excluant le dernier) continue-t-il à monter ?

**Hypothèses.**
- H1 : la stratégie `ts_momentum` (signe du rendement 12-1, taille ajustée pour 10 % de volatilité) a un Sharpe OOS positif après coûts.
- H0 : le Sharpe OOS est inférieur ou égal à 0.

**Données.** 14 actifs synthétiques (actions, ETF, dont un titre radié et un actif à tendance persistante, SYN_TREND).

**Méthode.**
1. Profil statistique (étape 6) : les exposants de Hurst des prix sont proches de 0,5 pour la plupart des actifs (marche aléatoire), 0,30 pour SYN_MEANREV.
2. Walk-forward **sur l'in-sample uniquement** : 6 combinaisons (lookback ∈ {126, 189, 252}, skip ∈ {0, 21}). Paramètres retenus au dernier pli : lookback 189, skip 21.
3. Backtest complet, puis séparation IS/OOS.

**Résultats.**

| | In-sample | Out-of-sample |
|---|---:|---:|
| Sharpe net | 0,63 | 0,46 |
| CAGR | 2,3 % | 1,6 % |
| Volatilité | — | 3,7 % |
| Drawdown max | — | −9,1 % |
| Rotation | — | 10,4 ×/an |

- Significativité OOS : t de Newey-West = 0,94 (p = 0,35) ; IC 95 % du Sharpe par bootstrap [−0,58 ; 1,54] ; PSR = 0,83.
- Walk-forward : Sharpe moyen d'entraînement 0,91 contre 0,45 en test (dégradation de 0,46) ; Deflated Sharpe = 0,33.
- Coûts (toute la période) : 0,65 → 0,56 → 0,48 → 0,22 pour ×0, ×1, ×2, ×5.
- Benchmark aléatoire : p-value empirique de 0,07.
- Risk Manager : approuvée. Compliance : seul l'avertissement « surapprentissage » (DSR < 0,5).

**Conclusion du système.** *Sharpe hors échantillon positif mais NON significatif au seuil de 5 % : H0 non rejetée.*

**Ce qu'il faut retenir.**
- Un Sharpe OOS de 0,46 « semble » correct, mais 4 ans de données ne suffisent pas à le distinguer de zéro.
- Le DSR de 0,33 rappelle que 6 variantes ont été essayées.
- La volatilité réalisée (3,7 %) est bien inférieure à la cible de 10 % : la plupart du temps, les signaux opposés des différents actifs se compensent.

**Limites.** Un seul jeu de données ; les krachs de momentum ne sont pas modélisés dans le générateur.

---

## Étude 2 — Le retour à la moyenne par z-score est-il exploitable ?

**Question.** Acheter les actifs qui s'écartent fortement sous leur moyenne mobile, et vendre ceux qui s'en écartent au-dessus, est-il rentable ?

**Méthode.** Stratégie `mean_reversion_z`, avec une grille de 9 combinaisons (lookback ∈ {10, 20, 40}, entrée ∈ {1 ; 1,5 ; 2}). Paramètres retenus : lookback 10, entrée 1,0, sortie 0,3.

**Résultats.**

| | In-sample | Out-of-sample |
|---|---:|---:|
| Sharpe net | −0,40 | −0,88 |
| CAGR | −4,6 % | −7,9 % |
| Drawdown max | — | −33,8 % |
| Rotation | — | 57,9 ×/an |
| Coût annuel | — | 1,74 % |

- Sans coûts, le Sharpe (toute la période) serait encore de −0,39 : la stratégie perd **avant même** les coûts.
- Walk-forward : Sharpe d'entraînement −0,16 → test −1,24 ; DSR = 0,02.
- Risk Manager : **veto** (drawdown, rotation, Sharpe OOS).

**Conclusion.** Rejetée. Sur ces données, seul SYN_MEANREV est réellement mean-reverting (Hurst 0,30). Appliquer la même règle aux 14 actifs, dont la plupart suivent une marche aléatoire ou une tendance, revient à parier contre le bruit et contre les tendances.

**Ce qu'il faut retenir.**
- Une propriété vraie pour un actif ne se généralise pas à un univers.
- Une rotation de 58 × par an transforme toute petite inefficacité en perte.
- Piste : restreindre l'univers aux actifs dont le Hurst (mesuré **sur l'in-sample**) est inférieur à 0,45.

---

## Étude 3 — La paire SYN_PAIR_A / SYN_PAIR_B est-elle cointégrée et exploitable ?

**Question.** Deux actifs du secteur énergie ont-ils une relation d'équilibre exploitable en arbitrage statistique ?

**Méthode.**
1. Test d'Engle-Granger et test de Johansen (étape 6).
2. Stratégie `pairs_trading` : le ratio de couverture est estimé sur les 504 jours **précédents** et réestimé tous les 63 jours ; z-score du spread sur 60 jours ; entrée à |z| > 2, sortie à |z| < 0,5.
3. Deux tailles : levier brut de 0,6 (étude 3a) et de 1,0 (étude 3b).

**Résultats statistiques.** Engle-Granger p = 7·10⁻¹⁷ (statistique −10,2), ratio de couverture 1,003 (valeur plantée : 1), demi-vie 8,6 jours (théorie : ln 2 / 0,08 = 8,7), rang de Johansen = 1.

**Résultats du backtest (OOS).**

| | 3a (levier 0,6) | 3b (levier 1,0) |
|---|---:|---:|
| Sharpe net | 1,82 | 1,82 |
| CAGR | 5,7 % | 9,7 % |
| Volatilité | 3,1 % | 5,2 % |
| Drawdown max | −2,7 % | −4,4 % |
| Poids max par jambe | 30 % | 50 % |
| Statut | **approuvée** | **bloquée** (`max_single_weight` > 35 %) |

- Significativité : t de Newey-West = 3,68 (p < 0,001) ; IC du Sharpe [1,19 ; 2,58] ; DSR = 0,98 (6 essais).
- Coûts : Sharpe 1,65 → 1,59 → 1,52 → 1,32 (×0 à ×5) : robuste.
- Benchmark aléatoire : p-value empirique de 0,00.
- Compliance : avertissement « biais de sélection » (univers choisi explicitement).

**Conclusion.** *H0 rejetée au seuil de 5 %.* L'effet est réel et significatif, **parce qu'il a été planté** dans les données.

**Ce qu'il faut retenir.**
- Le levier ne change pas le Sharpe, mais il change le risque de concentration. Le Risk Manager bloque la même stratégie à pleine taille : c'est une décision de **dimensionnement**, pas de qualité.
- L'avertissement de sélection est essentiel : en réalité, il faudrait expliquer pourquoi on a choisi cette paire **avant** de la tester (lien économique), ou tester toutes les paires et corriger les p-values.
- Les vraies paires cointégrées se « cassent » (fusion, changement de modèle d'affaires). Ce risque est absent ici.

---

## Étude 4 — Quelle méthode d'allocation pour un portefeuille diversifié ?

**Question.** Sur un portefeuille fictif de 8 actifs (4 actions, ETF actions, obligations et or, EUR/USD), quelle méthode d'optimisation donne le meilleur couple rendement/risque **hors échantillon** ?

**Méthode.** Chaque fin de mois, les poids sont recalculés avec les 252 derniers jours uniquement (covariance de Ledoit-Wolf, poids max 35 %), puis le portefeuille est backtesté avec coûts.

**Résultats (OOS 2021-2024).**

| Méthode | CAGR | Volatilité | Sharpe | DD max | Rotation/an |
|---|---:|---:|---:|---:|---:|
| Équipondéré | 3,2 % | 12,9 % | 0,31 | −19,9 % | 0,5 |
| Variance minimale | 0,2 % | 4,9 % | 0,06 | −6,8 % | 0,5 |
| Sharpe maximal | 4,5 % | 12,5 % | 0,42 | −26,5 % | 3,6 |
| Parité de risque | 1,0 % | 5,9 % | 0,19 | −9,6 % | 0,5 |
| HRP | −0,3 % | 4,1 % | −0,05 | −7,2 % | 0,5 |

In-sample, toutes les méthodes avaient un Sharpe d'environ 0,85 à 1,06 : la dégradation est générale, car la période 2021-2024 du jeu synthétique est moins favorable (indice synthétique −8,4 % sur la dernière année).

**Ce qu'il faut retenir.**
- Les méthodes défensives (variance minimale, HRP, parité de risque) **tiennent leur promesse sur le risque** (volatilité de 4 à 6 %, drawdowns trois fois plus faibles) mais pas forcément sur le rendement.
- Sharpe maximal : meilleur Sharpe OOS ici, mais le pire drawdown et une rotation 7 fois plus élevée. Il dépend de rendements espérés estimés, la quantité la plus bruitée en finance.
- L'équipondéré reste une référence difficile à battre (DeMiguel, Garlappi et Uppal, 2009).
- Les statistiques **ex ante** (page Portfolio) sont toujours plus flatteuses que les résultats **ex post**.

**Simulation de paper trading associée.** Parité de risque, 1 000 000 virtuels, 2023-2024 : 25 rééquilibrages, aucun ordre rejeté (les ordres supérieurs à 250 000 sont découpés), P&L simulé de −31 323.

---

## Étude 5 — Peut-on détecter les régimes de volatilité ?

**Question.** Les états calme et stress de l'indice synthétique peuvent-ils être identifiés, et à quel coût en causalité ?

**Données.** Rendements de SYN_IDX. La vérité terrain est connue : matrice de transition [[0,985 ; 0,015], [0,04 ; 0,96]], volatilité quotidienne du facteur marché de 0,8 % en calme et de 2,2 % en stress.

**Méthodes et résultats.**

| Méthode | Causale ? | Précision vs vérité |
|---|:---:|---:|
| HMM gaussien 2 états, **lissé** (ajusté sur toute la série) | non | 94,7 % |
| HMM **filtré** (fenêtre glissante de 756 j, réajusté tous les 126 j, état le plus probable à t) | oui | 87,6 % |
| Règle simple : vol 21 j > quantile 80 % des 252 j passés | oui | 83,1 % |

Le HMM lissé estime des états de volatilité annualisée nettement séparés (page Market Overview) et une durée moyenne de régime cohérente avec la matrice plantée.

**Ce qu'il faut retenir.**
- Les 7 points d'écart entre le lissé et le filtré sont **le prix de la causalité**. Un backtest qui utiliserait les régimes lissés serait biaisé (look-ahead caché).
- Une règle simple fait presque aussi bien qu'un HMM filtré, et elle est plus transparente.
- Usage : conditionner la taille des positions ou les limites de risque au régime filtré, et analyser les stratégies par régime (`historical_stress`).

**Limites.** Avec deux régimes nettement séparés, le cas est favorable ; sur des marchés réels, les régimes sont plus flous et plus nombreux.

---

## Étude 6 (bonus) — Une stratégie qui lit le futur est-elle détectée ?

**Question.** Que se passe-t-il si une stratégie utilise, par erreur, le rendement qu'elle va encaisser ?

**Méthode.** `lookahead_cheat` achète les actifs dont le rendement réalisé **après** l'exécution sera positif.

**Résultats.** Sharpe IS de 17,5 et OOS de 17,8 ; CAGR OOS de 323 % ; drawdown quasi nul ; t de Newey-West de 30 ; IC du Sharpe [16,7 ; 19,4].
Tous les indicateurs « disent » que la stratégie est extraordinaire.

**Contrôles.**
- Troncature : le signal en t change quand on retire les données postérieures (écart 0,0625) → **bloquant**.
- IC entre le poids en t et le rendement de t+2 : 0,69 (une stratégie honnête est à moins de 0,02) → **bloquant**.
- Plausibilité : Sharpe > 4 → **bloquant**.
- Risk Manager : rotation de 118 ×/an.

**Conclusion.** *REJETÉE par la Compliance.*

**Ce qu'il faut retenir.** La significativité statistique **ne protège pas** contre un biais : la p-value est excellente, et pourtant le résultat est faux. Seuls des contrôles de **procédure** (causalité, plausibilité) le détectent.

---

## Comment refaire ces études

```powershell
cd C:\Users\HP\projects\Autonomous-Quant-Research-System\backend
uv run aqrs demo                                   # tout, environ 2 à 3 minutes
uv run aqrs research "Le momentum est-il rentable ?" --strategy ts_momentum
uv run aqrs research "La paire est-elle cointégrée ?" --strategy pairs_trading --split 2020-01-01
```

Dans l'interface : *Quant Research Lab* (boutons prédéfinis), *Backtesting Studio* (comparaison), *Portfolio
Optimization* (étude 4), *Market Overview* (régimes), *Experiment History* (résultats et empreintes).
