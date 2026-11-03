# Rapport de démonstration AQRS

Date : 3 novembre 2026 · version 0.1.0 · PC : i7-1355U, 16 Go de RAM, sans GPU exploitable.

Légende des statuts :
- ✅ **Terminé** : implémenté et vérifié par des tests automatiques ou une exécution réelle ;
- 🟡 **Partiel** : fonctionne, mais une partie de la demande manque ;
- 🧪 **Prototype** : fonctionne, valeur ou robustesse encore limitée ;
- 🎭 **Simulation** : fonctionne sur des données ou une exécution simulées par nature ;
- ⛔ **Non implémenté**.

## 1. Ce qui fonctionne réellement

Vérifications effectuées pendant la réalisation :

| Vérification | Résultat |
|---|---|
| Tests automatiques backend (`uv run pytest`) | **82 tests réussis, 0 échec** (91 s) : unitaires, anti-biais, intégration (workflow, vetos, kill-switch, repli IA, API) |
| Couverture du code `aqrs` | 76 % (4 540 instructions). Moins couverts : connecteurs Yahoo/FRED/CSV (37 à 56 %), `fundamental` (15 %), `ml/models` et `ml/research` (18-20 %, exercés par la démo mais pas par la suite de tests), `demo.py` (0 %, exécuté deux fois à la main) |
| Lint `ruff check aqrs tests` | 0 avertissement (20 corrigés en phase 12) |
| Analyse de sécurité `bandit -ll` | 0 problème moyen ou élevé ; 15 faibles (appels `git` en sous-processus pour la version du code, `assert`, générateurs aléatoires non cryptographiques) |
| Type-check + build de l'interface (`tsc --noEmit`, `next build`) | 0 erreur ; 15 pages + page de détail générées |
| Visite automatisée des 15 pages (Playwright, 1440×900, avec actions) | 0 erreur console, 0 erreur HTTP, 0 débordement ; dashboard sans débordement en 390×844 |
| Démonstration complète `uv run aqrs demo` sur PostgreSQL/TimescaleDB + Redis + MLflow (Docker) | terminée en 140 s |
| Reproductibilité : seconde exécution dans un environnement isolé (SQLite) | **empreinte globale identique** `b5b3752754c8cd17…` (manifestes identiques ligne à ligne) |
| Infrastructure Docker | TimescaleDB (3 hypertables, chunks d'un an), Redis, MLflow : environ 400 Mo de RAM au total |
| MLflow | 14 runs enregistrés, 48 métriques chacun (paramètres, métriques IS/OOS, rapports en artefacts) |
| Workflow réel avec un LLM local | 179 s ; voir §4 |

## 2. Fonctionnalités démontrées et statut

### Données
| Fonctionnalité | Statut | Commentaire |
|---|---|---|
| Générateur synthétique à vérité terrain (18 actifs, 6 classes) | ✅ | propriétés retrouvées par les tests |
| Connecteur synthétique | ✅ | |
| Connecteur Yahoo (yfinance + cache Parquet) | 🟡 | code écrit ; **non exécuté pendant la réalisation** (aucun appel réseau effectué) |
| Connecteur FRED (CSV public + décalage de publication) | 🟡 | décalage testé ; téléchargement **non exécuté** |
| Connecteur CSV | 🟡 | code écrit, non couvert par un test dédié |
| Contrôle qualité (12 contrôles, score) | ✅ | |
| Dividendes, splits, détection de split non déclaré | ✅ | |
| Titres radiés / univers point-in-time | ✅ | |
| Stockage TimescaleDB, migrations Alembic | ✅ | migration appliquée sur une base vide ; aller-retour testé |
| Taux d'intérêt | 🎭 | un taux synthétique de type Vasicek ; pas de courbe des taux |

### Analyse et recherche
| Fonctionnalité | Statut | Commentaire |
|---|---|---|
| Indicateurs techniques (causaux) | ✅ | |
| ADF, KPSS, Engle-Granger, Johansen, demi-vie, Hurst, Ljung-Box, Jarque-Bera | ✅ | |
| Newey-West, bootstrap du Sharpe, PSR, DSR, corrections multiples | ✅ | |
| MCO/HAC, logit, ARIMA, GARCH, PCA, modèles factoriels, Fama-MacBeth, CAPM | ✅ | Fama-MacBeth sans test dédié (🟡) |
| Régimes HMM (lissé, filtré), règle de volatilité | ✅ | |
| Analyse macro (quadrants, indicateurs avancés, corrélations) | 🎭 | séries macro synthétiques ; avec FRED, non exécutée |
| Analyse fondamentale (ratios, DCF, comparables, accruals) | 🎭 | états financiers **fictifs** |
| Workflow en 13 étapes (LangGraph), relance, arrêt, vetos | ✅ | |
| Registre de 10 stratégies (dont un piège pédagogique) | ✅ | |
| Moteur de backtest multi-actifs, coûts, IS/OOS | ✅ | |
| Walk-forward, sensibilité aux coûts, sous-périodes, bootstrap, benchmark aléatoire | ✅ | |
| ML : 7 modèles, purge et embargo, importance, dérive | ✅ / 🧪 | pipeline ✅ ; pouvoir prédictif nul sur ces données (attendu) |
| K-means | 🧪 | fonction disponible, non exposée dans l'interface |
| VectorBT, Polars | ⛔ (non branchés) | installés ; moteur maison préféré (voir la pile technologique) |

### Portefeuille, risque, conformité
| Fonctionnalité | Statut | Commentaire |
|---|---|---|
| Markowitz, variance minimale, Sharpe maximal, parité de risque, HRP, Black-Litterman | ✅ | variance minimale identique à PyPortfolioOpt (10⁻⁵) |
| Frontière efficiente, contributions au risque, ré-optimisation glissante | ✅ | |
| VaR (historique, paramétrique, Cornish-Fisher, Monte Carlo), ES, Kupiec | ✅ | |
| Stress tests (4 scénarios hypothétiques) et pires séquences historiques | ✅ | scénarios illustratifs, à calibrer |
| Veto du Risk Manager | ✅ | |
| Contrôles de conformité (8) | ✅ | la triche est détectée par 3 contrôles |

### Agents, IA, exécution, interface
| Fonctionnalité | Statut | Commentaire |
|---|---|---|
| 10 agents, permissions par outil, tableau d'état | ✅ | Macro, Fundamental, ML et Portfolio sont appelés par l'API et la démo, pas par le workflow |
| Couche IA : registre, sonde, routeur, repli, quarantaine, usage et coûts | ✅ | repli testé avec des fournisseurs simulés |
| Appels réels Ollama (`qwen3.5:2b`) | ✅ | 64 s pour un test isolé ; 3 appels dans un workflow complet |
| Appel réel LM Studio (`ministral-3b`) | ✅ | 288 s (RAM saturée pendant le test) |
| `qwen3.5-pi` (9,7 B) dans un workflow | 🟡 | déclaré et détecté, **non exécuté** : RAM libre insuffisante avec Docker + interface (2,4 Go contre environ 6,2 Go requis) |
| Tool calling natif des LLM | ⛔ | remplacé par des sorties structurées contraintes |
| Paper trading (comptes, ordres, P&L, alertes, limites, découpage) | 🎭 ✅ | exécution simulée |
| Arrêt d'urgence global | ✅ | |
| Courtier réel | ⛔ (volontairement) | `LiveBrokerDisabled`, endpoint 403 |
| Audit chaîné | ✅ | |
| Suivi des expériences (base + MLflow) et rapports md/html | ✅ | |
| Interface : 15 pages | ✅ | données en temps réel : ⛔ (pas de flux de marché) |
| WebSocket des états d'agents | ⛔ | remplacé par un rafraîchissement toutes les 1,5 à 5 s |
| Image Docker de l'API (`--profile api`) | 🟡 | Dockerfile écrit, **image non construite** (environ 3 Go) |

## 3. Agents opérationnels

| Agent | Utilisé dans | Modèle IA réellement appelé pendant la démo |
|---|---|---|
| Central Orchestrator | workflow (13 étapes) | aucun (démo sans LLM) ; `qwen3.5-2b` en phase 9 |
| Market Data | workflow, étapes 3-4 | — (déterministe) |
| Technical Research | workflow, étape 5 ; Market Overview | — |
| Quantitative Research | workflow, étapes 2 et 6-10 | `qwen3.5-2b` en phase 9 (choix de stratégie) |
| Risk Manager | workflow, étape 11 ; Risk Center | `qwen3.5-2b` en phase 9 (avis consultatif) |
| Compliance & Audit | workflow, étape 12 | — |
| Machine Learning Researcher | démo, ML Lab | — |
| Portfolio Manager | démo, Portfolio, Paper Trading | — |
| Macroeconomic Research | API `/api/macro` | — (pas de page dédiée ; voir les limites) |
| Fundamental Analyst | API `/api/fundamental` | — (pas de page dédiée) |

## 4. Modèles locaux effectivement connectés

| Serveur | État | Modèles appelés avec succès |
|---|---|---|
| Ollama 0.40.8 (127.0.0.1:11434) | joignable, 11 modèles détectés | `qwen3.5:2b` : un test (64 s) et un workflow complet (choix d'hypothèse 92 s, avis de risque 23 s, commentaire 29 s) |
| LM Studio (127.0.0.1:1234) | joignable, 5 modèles détectés | `mistralai/ministral-3-3b` : un appel structuré (288 s) |

**Observation honnête sur la phase 9.** Qwen 2B a choisi une stratégie du registre (`mean_reversion_z`) et rédigé une hypothèse correcte sur le fond. Son « avis de risque » contient une **erreur d'unité** : il a écrit que la rotation « dépasse la limite de 25 % », alors que la limite est de 25 × le capital. Son commentaire final recopie surtout la conclusion chiffrée. Les décisions et les chiffres, eux, viennent du moteur. C'est exactement ce que l'architecture prévoit.

Modèles volontairement non utilisés automatiquement : `qwen3.8` 27 B (16,5 Go, trop lourd), `deepseek-r1:14b` et `gpt-oss-20b` (« à la demande »). Aucun modèle n'a été téléchargé. Le modèle chargé dans LM Studio par le test a été déchargé ensuite (`lms unload`).

## 5. Données utilisées

- **Jeu synthétique** (`generate_market(seed=42)`, 2015-2024) : 18 actifs, macro mensuelle, états financiers fictifs. Il est exporté dans `demo/data/` (`synthetic_adj_close.csv`, `synthetic_macro.csv`, `synthetic_true_regimes.csv`, `fictional_portfolio_weights.csv`).
- **Aucune donnée réelle** n'a été téléchargée pendant la réalisation.

## 6. Résultats obtenus (synthétiques)

| Étude | Statut | Sharpe IS | Sharpe OOS | CAGR OOS | DD max OOS | Raison |
|---|---|---:|---:|---:|---:|---|
| Momentum temporel | completed | 0,63 | 0,46 | 1,6 % | −9,1 % | non significatif (p = 0,35) |
| Mean reversion z-score | vetoed | −0,40 | −0,88 | −7,9 % | −33,8 % | drawdown, rotation, Sharpe |
| Paire cointégrée (levier 0,6) | completed | 1,41 | 1,82 | 5,7 % | −2,7 % | significatif (p < 0,001), DSR 0,98 |
| Paire cointégrée (levier 1,0) | vetoed | 1,41 | 1,82 | 9,7 % | −4,4 % | concentration de 50 % > 35 % |
| Piège look-ahead | vetoed | 17,5 | 17,8 | 323 % | ~0 % | 3 contrôles de conformité |

- Portefeuilles (OOS 2021-2024) : Sharpe maximal 0,42, équipondéré 0,31, parité de risque 0,19, variance minimale 0,06, HRP −0,05.
- Régimes : 94,7 % (HMM lissé), 87,6 % (HMM filtré causal), 83,1 % (règle de volatilité).
- ML (LightGBM, SYN_TREND) : AUC OOS 0,507, surapprentissage signalé (écart 0,41), aucune fuite détectée.
- Paper trading : parité de risque, 1 000 000 virtuels, 2023-2024, 25 rééquilibrages, 0 ordre rejeté, P&L simulé −31 323.
- Arrêt d'urgence : simulation stoppée le 2 janvier 2024 sans aucun ordre ; workflow refusé.

Détails et interprétation : `documentation/learning/RESEARCH_EXAMPLES.md`. Fichiers : `demo/outputs/` (`DEMO_RESULTS.md`, `demo_summary.json`, `manifest.json`, `charts/`, `screenshots/`) et `reports/`.

## 7. Limites de la démonstration

1. **Données synthétiques** : elles prouvent que les méthodes retrouvent des propriétés connues, pas qu'une stratégie fonctionne sur les marchés.
2. Les connecteurs Yahoo et FRED n'ont pas été exécutés (aucun appel réseau pendant la réalisation).
3. Les LLM ont été testés avec de petits modèles (2-3 B), lents sur CPU (1 à 5 min par appel). Le modèle 9 B n'a pas pu tourner en même temps que Docker et l'interface.
4. Le modèle d'exécution est simplifié : clôture, coûts linéaires, pas d'impact de marché, pas de coût d'emprunt pour la vente à découvert.
5. Les scénarios de stress sont hypothétiques.
6. L'API n'a pas d'authentification (usage local uniquement).
7. Le terminal de paper trading manuel garde ses comptes en mémoire : un redémarrage de l'API perd l'horloge des comptes manuels (l'historique reste en base).
8. MLflow contient aussi les runs d'essai antérieurs à la démo finale (non supprimés).

## 8. Fonctionnalités non terminées

- Pages dédiées pour l'analyse macro et fondamentale (API disponible, pas d'écran).
- Flux temps réel et WebSocket des agents.
- Image Docker de l'API non construite et non testée.
- Branchement de VectorBT et de Polars.
- Gestion des vintages de données macro (ALFRED).
- Données fondamentales réelles.
- Optimisation d'hyperparamètres ML avec correction du data snooping.
- Authentification et rôles.

## 9. Prochaines étapes proposées

1. Brancher des données réelles (Yahoo : SPY, TLT, GLD, EURUSD=X, BTC-USD ; FRED : CPI, FEDFUNDS, UNRATE) et relancer les 5 études : les comparer aux résultats synthétiques.
2. Tester `qwen3.5-pi` en arrêtant temporairement MLflow et l'interface, pour libérer environ 6 Go.
3. Ajouter les pages Macro et Fondamental.
4. Construire et tester l'image Docker de l'API.
5. Ajouter une boucle « l'agent Quant propose N variantes → walk-forward → DSR corrigé de N ».
6. Authentification locale avant toute exposition réseau.
