# Pile technologique expliquée

Versions **installées et vérifiées** le 2 novembre 2026 (`backend/uv.lock`, `frontend/package-lock.json`).
Pour chaque technologie : **ce qu'elle fait · pourquoi · alternatives · avantages · inconvénients · dépendances · importance**.

Légende d'importance : ★★★ indispensable · ★★ importante · ★ confort / optionnelle.

## Backend

| Technologie | Version | Rôle dans AQRS | Importance |
|---|---|---|---|
| Python | 3.12 (géré par uv) | langage du moteur et de l'API | ★★★ |
| uv | 0.12 | environnement virtuel, verrouillage des versions | ★★ |
| FastAPI | 0.162 | API REST | ★★★ |
| Pydantic / pydantic-settings | 2.14 | validation des requêtes, des sorties LLM et de la configuration | ★★★ |
| Uvicorn | 0.54 | serveur ASGI | ★★★ |
| SQLAlchemy + Alembic | 2.x / 1.x | accès base et migrations | ★★★ |
| psycopg 3 | 3.2+ | pilote PostgreSQL | ★★ |
| Typer | 0.12+ | interface en ligne de commande `aqrs` | ★ |

- **Python** : l'écosystème scientifique de référence (NumPy, SciPy, statsmodels, scikit-learn, PyTorch). Alternatives : R (statistiques), Julia (performance), C++ (latence). Inconvénient : lent en boucle pure. Le moteur de backtest boucle sur les dates (2 600 itérations, environ 0,3 s), ce qui reste acceptable. La version 3.12 a été choisie plutôt que 3.13 ou 3.14, car toutes les bibliothèques (torch, vectorbt/numba, cvxpy) y ont des binaires.
- **uv** : installe environ 2 Go de paquets en quelques minutes et produit un `uv.lock` reproductible. Alternatives : pip + venv, Poetry, conda. Un index PyTorch « CPU » est déclaré (`pyproject.toml`) pour éviter de télécharger CUDA (inutile avec le GPU MX570 de 2 Go).
- **FastAPI** : typage, documentation automatique (`/docs`), validation par Pydantic. Alternatives : Flask, Django REST. Les calculs longs sont confiés à un pool de threads (`api/jobs.py`) : l'API répond immédiatement avec un identifiant de tâche.
- **Pydantic** : c'est la **barrière** entre les LLM et le moteur (un JSON non conforme est rejeté). Il valide aussi les requêtes et lit la configuration (`AQRS_*`).
- **SQLAlchemy / Alembic** : un même code fonctionne sur SQLite (tests, mode léger) et PostgreSQL/Timescale (mode complet). La migration initiale crée les hypertables (`backend/migrations/versions/`).

## Finance quantitative et ML

| Technologie | Version | Usage | Importance |
|---|---|---|---|
| NumPy | 2.2 | calcul vectoriel | ★★★ |
| pandas | 3.1 | séries temporelles, panels | ★★★ |
| Polars | 2.1 | installé, non utilisé (voir ci-dessous) | ★ |
| SciPy | 1.18 | optimisation (parité de risque), distributions, classification hiérarchique (HRP) | ★★★ |
| statsmodels | 0.15 | ADF, KPSS, cointégration, Johansen, ARIMA, MCO/HAC, logit, Ljung-Box | ★★★ |
| arch | 8.0 | GARCH | ★★ |
| scikit-learn | 1.9 | Random Forest, HistGB, logistique, K-means, Ledoit-Wolf, importance par permutation | ★★★ |
| XGBoost | 3.4 | boosting régularisé | ★★ |
| LightGBM | 4.7 | boosting rapide | ★★ |
| hmmlearn | 0.3 | HMM gaussien | ★★ |
| PyTorch (CPU) | 2.15 | MLP, LSTM | ★ |
| CVXPY | 1.9 (solveurs CLARABEL, OSQP, SCS, HiGHS) | Markowitz, variance minimale, Sharpe maximal | ★★★ |
| PyPortfolioOpt | 1.6 | **référence de contrôle** dans les tests | ★ |
| VectorBT | 0.28 | installé, non utilisé par le moteur (voir ci-dessous) | ★ |
| yfinance / pandas-datareader / httpx | 1.7 / 0.10 / 0.27+ | données réelles (Yahoo, FRED) | ★★ |
| Plotly | 5.24 | graphiques des rapports HTML | ★★ |

Remarques importantes :
- **pandas 3** : le mode *copy-on-write* est activé par défaut. Le code évite les modifications en place ambiguës.
- **Plotly < 6** : VectorBT 0.28 utilise un type de graphique (`scattermapbox`) supprimé dans Plotly 6. La version a été bloquée en 5.24 pour qu'il reste importable.
- **VectorBT** : demandé dans le cahier des charges et installé, mais le moteur de backtest est écrit à la main (`backtest/engine.py`). Raison : contrôler et **documenter** chaque convention (délai d'exécution imposé, dérive des poids, liquidation des titres radiés, coûts dépendant de la volatilité), et pouvoir tester chaque ligne. VectorBT reste une alternative rapide pour explorer de grandes grilles (non branchée).
- **Polars** : installé pour de futurs traitements volumineux (données intrajournalières). Avec environ 50 000 lignes, pandas suffit.
- **PyPortfolioOpt** : son HRP est incompatible avec SciPy 1.18 (attribut privé supprimé). AQRS a sa propre implémentation, testée sur ses propriétés théoriques (cas à 2 actifs = inverse de la variance).
- **PyTorch** : volontairement petit (un LSTM de 16 unités). Le PC n'a pas de GPU exploitable, et sur des rendements journaliers les réseaux ne font pas mieux que la logistique (voir démo).

## Agents et IA

| Technologie | Version | Usage | Importance |
|---|---|---|---|
| LangGraph | 1.2 | graphe d'états du workflow (13 nœuds, arêtes conditionnelles) | ★★ |
| Ollama | 0.40.8 (déjà installé) | serveur de modèles locaux, API `/api/chat` | ★★ |
| LM Studio | déjà installé | serveur compatible OpenAI `/v1` | ★ |
| Sorties structurées | JSON Schema (Ollama `format`, OpenAI `response_format`) | contraindre les LLM | ★★★ |

- **LangGraph** : le workflow est un `StateGraph`. Après chaque étape, une arête conditionnelle dirige vers le rapport si l'orchestrateur a décidé d'arrêter. Alternatives : orchestration Python simple (suffisante ici), Prefect/Airflow (tâches planifiées), CrewAI/AutoGen (plus « conversationnels », moins contrôlables). Avantage : visualisation et extension faciles (boucles de révision, points de validation humaine). Inconvénient : une dépendance de plus pour un graphe linéaire.
- **Pourquoi pas le « tool calling » libre** : laisser un LLM de 2 à 9 milliards de paramètres appeler des outils à sa guise sur CPU serait lent (une à plusieurs minutes par tour) et peu fiable. AQRS utilise le principe du tool calling **côté code** (chaque agent appelle des outils autorisés) et réserve au LLM des **choix structurés**.
- **Ollama** : la réflexion est coupée (`think: false`). Sans cela, Qwen 3.5 peut réfléchir plusieurs minutes avant de répondre (constat fait sur ce PC). Le paramètre `keep_alive: 5m` libère la RAM.

## Données et infrastructure

| Technologie | Version | Usage | Importance |
|---|---|---|---|
| PostgreSQL + TimescaleDB | `timescale/timescaledb:latest-pg16` | séries OHLCV, macro, paper (hypertables, chunks d'un an), expériences | ★★ |
| Redis | 7-alpine | état partagé (arrêt d'urgence) | ★ |
| MLflow | 3.17.2 (Docker) | suivi des expériences et des artefacts | ★★ |
| Docker Compose | 28.5 | lancement des services | ★★ |
| SQLite | inclus | mode léger, tests | ★★★ |
| Parquet (pyarrow) | 16+ | cache des données Yahoo/FRED | ★ |

- **TimescaleDB** : PostgreSQL avec partitionnement temporel automatique (hypertables), utile quand les données deviennent volumineuses (intrajournalier). Pour 50 000 lignes journalières, PostgreSQL seul suffirait. Alternatives : InfluxDB, QuestDB, ClickHouse, ou simplement des fichiers Parquet.
- **Redis** : ici, seulement l'état de l'arrêt d'urgence (partagé entre processus). Si Redis tombe, le fichier `var/state.json` prend le relais. C'est un usage minimal, assumé.
- **MLflow** : interface web (http://127.0.0.1:5050) pour comparer les runs (paramètres, métriques IS/OOS, rapports en artefacts). Deux réglages ont été nécessaires sur ce PC : `--workers 1` et `MLFLOW_SERVER_ENABLE_JOB_EXECUTION=false`, sans quoi MLflow 3 lançait une dizaine de processus d'environ 200 Mo chacun.
- **Docker** : l'infrastructure consomme environ 400 Mo au total (mesuré) : Timescale ≈ 45 Mo au repos, Redis ≈ 7 Mo, MLflow ≈ 350 Mo. L'API peut aussi tourner en conteneur (`--profile api`), mais l'image (PyTorch compris) est lourde : en développement, elle tourne via `uv`.
- **Ports** : 5434 (Postgres ; le 5433 est déjà pris par le projet CareerOS), 6380 (Redis), 5050 (MLflow), 8100 (API), 3100 (interface).

## Frontend

| Technologie | Version | Usage | Importance |
|---|---|---|---|
| Next.js (App Router) | 16.4 | application React, routage des 15 pages, relais `/api` vers FastAPI | ★★★ |
| React | 19.3 | composants | ★★★ |
| TypeScript | 5.9 | typage | ★★ |
| Tailwind CSS | 4.3 | styles (thème sombre défini dans `app/globals.css`) | ★★ |
| Plotly.js (dist-min) | 4.2 | graphiques interactifs, chargé à la demande côté client | ★★ |
| Lightweight Charts | 5.2 | chandeliers (Market Overview) | ★ |
| SWR | 2.5 | récupération et rafraîchissement des données | ★★ |
| IBM Plex Sans / Mono (fontsource) | 5.3 | typographie hors ligne, chiffres tabulaires | ★ |

- **Relais Next → FastAPI** (`next.config.ts`) : une seule origine pour le navigateur, pas de CORS à gérer côté client.
- **TypeScript 5.9 plutôt que 7** : TypeScript 7 (réécriture native) venait de sortir ; Next.js 16 est validé avec la branche 5.x.
- **Plotly sans wrapper React** : un petit composant (`components/Plot.tsx`) charge `plotly.js-dist-min` à la demande. Cela fait une dépendance de moins et évite les conflits de versions entre React 19 et le wrapper.

## Tests et qualité

| Outil | Usage |
|---|---|
| pytest (+ hypothesis, pytest-cov) | tests unitaires, anti-biais, intégration ; aucun service externe requis (SQLite temporaire, IA en mode `none`) |
| ruff | lint et style |
| mypy | typage statique (partiel) |
| bandit | analyse de sécurité du code Python |
| Playwright (Chromium déjà présent) | captures des 15 pages, vérification des erreurs console |

## Ce qui n'a PAS été utilisé, et pourquoi

| Demandé | Statut | Raison |
|---|---|---|
| VectorBT | installé, non branché | moteur maison pour contrôler et tester chaque convention |
| Polars | installé, non utilisé | volume de données faible |
| AsyncIO de bout en bout | partiel | les calculs sont CPU-bound : threads plus simples ; FastAPI reste asynchrone pour l'I/O |
| Tool calling natif des LLM | non | lent et peu fiable sur CPU avec des modèles de 2 à 9 B ; sorties structurées à la place |
| GPU | non | MX570 de 2 Go, insuffisant |
