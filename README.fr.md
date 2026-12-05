<p align="right"><sub><a href="./README.md">Read in English</a></sub></p>

# AQRS — Autonomous Quant Research System

Laboratoire de recherche quantitative assisté par des agents IA **locaux**. AQRS reproduit la démarche d'un
département de recherche : collecte et validation des données, hypothèses testables, modèles statistiques et ML,
backtests avec coûts, walk-forward, optimisation de portefeuille, contrôle des risques, audit des biais, rapports
traçables et paper trading.

> **Avertissements**
> - Aucune transaction réelle : l'exécution est **simulée** (paper trading). Aucun adaptateur de courtier n'est actif.
> - Par défaut, toutes les données sont **synthétiques** (graine 42) et étiquetées comme telles partout. Les performances affichées sont des simulations, pas des performances réelles, et ne constituent pas un conseil en investissement.
> - Les LLM ne calculent **aucun** chiffre : ils choisissent parmi des options testables et rédigent des commentaires. Le système fonctionne entièrement sans IA (`AQRS_AI_MODE=none`).

## Démarrage rapide

```powershell
git clone https://github.com/Ngoda-Boece/aqrs; cd aqrs
docker compose up -d                       # TimescaleDB :5434, Redis :6380, MLflow :5050
cd backend
uv run alembic upgrade head                # première fois
uv run aqrs demo                           # démonstration complète (environ 2 à 3 min) -> demo/outputs/
uv run aqrs serve                          # API http://127.0.0.1:8100/docs
# 2e terminal
cd ..\frontend; npm run build; npm run start   # interface http://127.0.0.1:3100
```

Sans Docker : laissez `AQRS_DATABASE_URL`, `AQRS_REDIS_URL` et `AQRS_MLFLOW_URI` vides (SQLite et fichiers locaux).

## Ce qui est dedans

| Domaine | Contenu |
|---|---|
| Données | générateur synthétique à vérité terrain (18 actifs), connecteurs Yahoo / FRED / CSV, 12 contrôles qualité, dividendes et splits, titres radiés |
| Quant | RSI, MACD, Bollinger, ATR… ; ADF, KPSS, Engle-Granger, Johansen, Hurst, Newey-West, bootstrap, PSR, DSR ; MCO, logit, ARIMA, GARCH, PCA, modèles factoriels, Fama-MacBeth ; HMM |
| ML | 7 modèles (logistique, RF, HistGB, XGBoost, LightGBM, MLP, LSTM), walk-forward purgé avec embargo, importance, dérive PSI/KS |
| Backtest | multi-actifs, délai d'exécution imposé, coûts, rebalancement, attribution, IS/OOS strict, walk-forward, robustesse |
| Portefeuille | Markowitz, variance minimale, Sharpe maximal, parité de risque, Black-Litterman, HRP |
| Risque | VaR (4 méthodes), ES, Kupiec, stress tests, **veto** chiffré |
| Conformité | look-ahead (troncature + IC futur), survivant, fuite ML, coûts, surapprentissage, plausibilité, reproductibilité |
| Agents | 10 agents, orchestrateur LangGraph en 13 étapes, permissions par outil, chaînes de modèles avec repli |
| IA locale | Ollama + LM Studio détectés, registre, routeur, quarantaine, suivi des jetons et coûts |
| Traçabilité | expériences (base + MLflow), rapports Markdown/HTML, audit chaîné SHA-256, empreintes de reproductibilité |
| Interface | 15 pages, thème sombre, bouton d'arrêt général |

## Documentation

- `documentation/learning/` : **8 documents pédagogiques** (fonctionnalités, glossaire, modèles mathématiques, agents, technologies, importance et usage, guide d'utilisation, études de cas).
- `documentation/DEMO_REPORT.md` : ce qui fonctionne réellement, avec le statut de chaque fonctionnalité.
- `documentation/ARCHITECTURE.md` · `documentation/PROGRESS.md`.

## Tests

```powershell
cd backend; uv run pytest; uv run ruff check aqrs tests
cd ..\frontend; npx tsc --noEmit; npm run build
```

## Licence

[Apache-2.0](./LICENSE).
