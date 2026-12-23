# Architecture d'AQRS

## 1. Inspection initiale (phase 1, 2 novembre 2026, en lecture seule)

| Élément | Constat |
|---|---|
| Dossier projets | dossier de projets de l'auteur (20 projets et livrables existants, aucun modifié) |
| Matériel | i7-1355U (10 cœurs / 12 threads), 16 Go de RAM (2 à 6 Go libres selon le moment), GPU MX570 2 Go (inutilisable pour l'entraînement), 128 Go libres |
| Outils | Python 3.11 à 3.14 via uv 0.12, Node 22.23, Docker 28.5 (8 Go alloués), Git 2.53, ffmpeg |
| Ports déjà pris | 11434 (Ollama), 1234 (LM Studio), 8000 et 5000 (python), 5433 (Postgres de CareerOS) |
| Ollama 0.40.8 | qwen3.5-pi (9,7 B, ctx 32k), qwen3.5 9,7 B, qwen3.5 2 B et 0,8 B, qwen3.8 27 B, deepseek-r1 14 B, DeepSeek-Coder 6,7 B, qwen2.5-coder 3 B, granite-code 3 B, gemma3 1 B |
| LM Studio | qwen3.5-2b, ministral-3-3b, gpt-oss-20b, dolphin3.0-llama3.1-8b, nomic-embed-text v1.5 |
| « Pi » | agent de code (`~/.pi/agent`) qui utilise Ollama ; ce n'est pas un modèle |

## 2. Vue d'ensemble

```
 Navigateur ──► Next.js 16 (port 3100, 15 pages) ──relais /api──► FastAPI (port 8100)
                                                                     │  tâches longues : pool de threads (api/jobs.py)
                                                                     ▼
            ┌──────────── Orchestrateur LangGraph : workflow en 13 étapes (research/workflow.py) ─────────────┐
            │  Market Data · Technical · Quant · Risk (veto) · Compliance (veto)  [+ Macro, Fundamental, ML, PM] │
            └──────┬───────────────────────────────┬──────────────────────────────────────────────────────────┘
                   │ outils autorisés (agents.yaml)  │ appels LLM structurés
                   ▼                                 ▼
   Moteur quantitatif déterministe        Couche IA : Registry · Capability · Router · Fallback · Usage/Coûts
   data · quant · ml · backtest ·          providers : Ollama (/api/chat) · OpenAI-compat (LM Studio) · none
   portfolio · risk · compliance · paper
                   │
                   ▼
   PostgreSQL + TimescaleDB (5434) · Redis (6380) · MLflow (5050) · fichiers (reports/, var/)
   └─ repli automatique : SQLite · state.json · MLflow SQLite locale
```

## 3. Arborescence

```
Autonomous-Quant-Research-System/
├── README.md · docker-compose.yml · .env.example · .gitignore
├── config/                 models.yaml · risk_limits.yaml · agents.yaml · data_sources.yaml
├── backend/
│   ├── pyproject.toml · uv.lock · Dockerfile · alembic.ini · migrations/
│   ├── aqrs/
│   │   ├── core/          settings, config YAML, logs JSON, audit chaîné, kill-switch, état partagé, reproductibilité
│   │   ├── db/            modèles SQLAlchemy, session, hypertables
│   │   ├── data/          synthétique, connecteurs (synthetic, yahoo, fred, csv), validation, opérations sur titres, univers, dépôt
│   │   ├── quant/         indicateurs, tests statistiques, modèles économétriques, régimes, macro
│   │   ├── fundamental/   ratios, DCF, comparables, qualité des résultats
│   │   ├── ml/            features, validation purgée, modèles, expérience ML, dérive
│   │   ├── backtest/      moteur, métriques, stratégies, walk-forward et robustesse
│   │   ├── portfolio/     optimiseurs
│   │   ├── risk/          mesures, stress, limites et veto
│   │   ├── compliance/    contrôles de biais et d'audit
│   │   ├── paper/         courtier simulé, simulation pilotée
│   │   ├── ai/            providers, registry, router, usage
│   │   ├── agents/        socle, 10 agents, schémas des sorties LLM
│   │   ├── research/      workflow 13 étapes, suivi (base + MLflow), rapports
│   │   ├── api/           application FastAPI, routes, tâches, sérialisation
│   │   ├── demo.py · cli.py
│   └── tests/             unit/ · bias/ · integration/
├── frontend/              Next.js : app/ (15 pages), components/, lib/
├── demo/                  data/ (jeu synthétique exporté, portefeuille fictif) · outputs/ (résultats, graphiques, captures)
├── reports/               rapports des expériences (md, html, csv)
└── documentation/         ARCHITECTURE.md · PROGRESS.md · DEMO_REPORT.md · learning/ (8 documents pédagogiques)
```

## 4. Décisions d'architecture

| Décision | Raison |
|---|---|
| Les LLM ne calculent aucun chiffre | fiabilité, reproductibilité ; modèles locaux petits et lents |
| Sorties LLM = choix dans une liste fermée + texte, validés par Pydantic | empêcher les hypothèses non testables et les chiffres inventés |
| Mode `none` toujours en fin de chaîne | le système fonctionne entièrement sans IA |
| Veto du risque = règle codée | indépendance ; aucun agent ne peut le contourner |
| Délai d'exécution ≥ 1 imposé dans le moteur | supprime le look-ahead le plus courant à la source |
| Moteur de backtest écrit à la main (et non VectorBT) | conventions explicites, testées, documentées |
| SQLite par défaut, Postgres/Timescale via `.env` | tests et démo sans Docker ; mode complet disponible |
| Données synthétiques à vérité terrain | valider les méthodes avant de les appliquer au réel |
| Audit chaîné SHA-256 | détecter toute altération de l'historique |
| Reproductibilité par empreintes | données, rendements et manifeste de la démo |
| Infrastructure Docker bridée en mémoire | laisser de la RAM aux modèles locaux sur un PC de 16 Go |

## 5. Flux d'une recherche

1. `POST /api/research` → `jobs.submit` → `run_research(req)` dans un thread.
2. `guard("workflow:start")` (arrêt d'urgence), graine fixée, identifiant `EXP-AAAAMMJJ-HHMMSS-xxxxxx`.
3. Graphe LangGraph : 12 nœuds supervisés (chronométrés, relancés une fois en cas d'erreur, arêtes conditionnelles vers le rapport en cas d'arrêt), puis le nœud rapport, toujours exécuté.
4. Décision : Compliance bloquante → `vetoed` ; Risk Manager bloquant → `vetoed` ; sinon `completed` avec un verdict sur H0.
5. Écriture des rapports (`reports/`), MLflow (paramètres, métriques, artefacts), table `experiments`, audit.

## 6. Sécurité

- Aucune clé dans le code ; `.env` exclu de Git ; seules des adresses locales sont configurées.
- Permissions par agent, journalisation de chaque outil, appel LLM, décision et ordre.
- Arrêt d'urgence global (API, interface, CLI) ; relâchement par un humain uniquement (corps JSON `{"confirm": true}` exigé).
- Défense CSRF : les requêtes qui modifient l'état et portent un en-tête `Origin` étranger (hors `AQRS_CORS_ORIGINS` et l'API elle-même) sont refusées (403) et journalisées.
- Aucune exécution réelle : pas d'adaptateur de courtier actif, `LiveBrokerDisabled`, `POST /api/paper/live` → 403.
- Contrôles pré-négociation sur les ordres simulés.
- Rapports servis avec contrôle de chemin (pas de traversée de répertoire, testé).
- API liée à 127.0.0.1 ; ports Docker liés à 127.0.0.1.
- Limites : pas d'authentification sur l'API (usage local mono-utilisateur) ; à ajouter avant toute exposition réseau.
