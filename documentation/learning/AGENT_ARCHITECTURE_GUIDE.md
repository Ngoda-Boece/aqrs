# Guide de l'architecture multi-agents

## 1. Principe directeur

AQRS sépare strictement deux mondes.

| Moteur quantitatif (Python déterministe) | Agents IA (LLM locaux) |
|---|---|
| calcule **tous** les chiffres : prix, tests, backtests, risques | choisissent parmi des options **testables**, rédigent des commentaires |
| reproductible (graine, empreintes SHA-256) | non déterministes, lents sur CPU |
| vérifié par 82 tests automatiques | sorties validées par un schéma Pydantic, sinon rejetées |
| fonctionne sans IA | toujours remplaçables par un gabarit déterministe |

Un agent AQRS est donc un **objet Python** qui possède :

1. une liste d'outils autorisés (`config/agents.yaml`) ;
2. une chaîne de modèles IA (`config/models.yaml`, section `agents`) se terminant toujours par `none` ;
3. des méthodes métier qui appellent les outils du moteur ;
4. une trace dans le tableau d'état (`BOARD`) et dans la piste d'audit chaînée.

Code commun : `backend/aqrs/agents/base.py` (`Agent.tool`, `Agent.think`, `StatusBoard`).

```
             ┌──────────────────── Central Orchestrator (LangGraph) ────────────────────┐
 question ─► │ 1 Question → 2 Hypothèse → 3 Données → 4 Validation → 5 Features → 6 Modèle │
             │ → 7 Walk-forward → 8 OOS → 9 Backtest → 10 Coûts → 11 Risque → 12 Robustesse │
             │ → 13 Rapport                                                                  │
             └──────────────┬──────────┬──────────┬───────────┬───────────┬─────────────────┘
                     Market Data   Technical   Quant Research   Risk Manager   Compliance
                       (2-4)         (5)        (2, 6-10)         (11, veto)    (12, veto)
                 Macro, Fundamental, ML Researcher, Portfolio Manager : appelés par l'API / la démo
```

## 2. Mécanismes transverses

### 2.1 Permissions par outil
`Agent.tool("risk.veto", fn, ...)` vérifie le motif (`fnmatch`) dans la liste de l'agent. Un appel non autorisé
lève `PermissionDenied` et produit un événement `agent.permission_denied` dans l'audit (test
`test_agent_permissions_enforced` : l'agent Technical ne peut pas appeler `risk.veto`).

### 2.2 Routage des modèles et repli
`Agent.think(system, prompt, Schema, fallback)` passe par `ModelRouter.structured` (`ai/router.py`) :

1. la sonde (`ModelRegistry.probe`, cache de 60 s) indique les modèles **réellement** présents ;
2. pour chaque modèle de la chaîne : on le saute s'il est indisponible, en quarantaine ou « à la demande » ; sinon on fait un appel avec schéma JSON (`format` côté Ollama, `response_format` côté LM Studio) ;
3. la réponse est nettoyée (balises `<think>` retirées), puis validée par Pydantic. En cas d'échec (délai, JSON invalide, champ manquant), le modèle passe en quarantaine pendant 5 min et on essaie le suivant ;
4. le dernier maillon `none` appelle la fonction `fallback()` : un gabarit construit à partir des chiffres du moteur.

Chaque tentative est journalisée (`ai/usage.py`) : modèle, jetons, latence, coût (0 € en local), erreur, repli.

### 2.3 Arrêt d'urgence
`core/killswitch.py::guard` est appelé avant chaque outil, chaque appel LLM, chaque étape du workflow, chaque tâche de l'API
et chaque ordre simulé. Un agent **ne peut pas** relâcher l'arrêt (`release(actor != "human")` lève `PermissionError`).

### 2.4 Audit chaîné
`core/audit.py` : chaque événement contient le hash SHA-256 du précédent. `verify_chain()` recalcule toute la chaîne :
une ligne modifiée après coup est détectée (page Settings, commande `uv run aqrs audit-verify`).

### 2.5 Mode dégradé
| Panne | Comportement |
|---|---|
| Ollama / LM Studio arrêtés | quarantaine, puis repli sur le gabarit (`none`) ; le workflow continue |
| Redis arrêté | l'état (kill-switch) est lu et écrit dans `var/state.json` |
| MLflow arrêté | repli sur une base MLflow SQLite locale, puis en dernier recours journalisation en base seulement |
| PostgreSQL arrêté | utiliser `AQRS_DATABASE_URL=sqlite:///...` (configuration par défaut sans `.env`) |
| Étape en erreur | une relance automatique, puis statut `failed` et rapport documentant l'arrêt |

## 3. Les dix agents

Format : **rôle · responsabilités · outils · modèle IA · entrées · sorties · interactions · limites d'autonomie · validation**.

### Agent 1 — Central Orchestrator
- **Rôle** : coordonner le workflow de recherche en 13 étapes.
- **Responsabilités** : distribuer les étapes aux agents ; chronométrer ; relancer une étape en erreur (une fois) ; arrêter si les données sont invalides ; appliquer les vetos ; rédiger la conclusion chiffrée ; enregistrer l'expérience (base + MLflow + rapport).
- **Outils** : `workflow.*`, `audit.read`, `experiments.*`.
- **Modèle** : `qwen3.5-pi` → `qwen3.5-2b` → `none` (uniquement pour le commentaire final si `use_llm=true`).
- **Entrées** : `ResearchRequest` (question, stratégie, univers, dates, séparation IS/OOS, coûts, graine).
- **Sorties** : objet expérience (statut `completed` / `vetoed` / `failed`), rapports `.md` et `.html`, courbe de capital `.csv`.
- **Interactions** : appelle Market Data, Technical, Quant, Risk et Compliance, dans cet ordre.
- **Limites d'autonomie** : ne peut ni lever un veto, ni changer les limites de risque, ni lancer d'ordre.
- **Validation** : la conclusion est **calculée** (règles sur Sharpe, p-value, vetos) ; le LLM ne fait que la commenter, avec l'instruction de ne citer aucun chiffre nouveau.
- **Code** : `research/workflow.py` (graphe LangGraph `build_graph`, décorateur `node`).

### Agent 2 — Market Data Agent
- **Rôle** : collecte, nettoyage, contrôle qualité, stockage.
- **Outils** : `data.fetch`, `data.validate`, `data.store`, `data.read`.
- **Modèle** : `qwen3.5-2b` (non utilisé dans le workflow actuel : toutes ses tâches sont déterministes).
- **Entrées** : symboles, dates, source (`synthetic`, `yahoo`, `csv`).
- **Sorties** : `Dataset` (prix nettoyés, rapports qualité, actions de nettoyage, informations sur les actifs, liste des titres radiés connus).
- **Limites** : ne comble jamais une donnée manquante par interpolation.
- **Validation** : `validate_ohlcv` (doublons, NaN, OHLC, barres manquantes, valeurs extrêmes, splits non déclarés…) ; un rapport en erreur arrête le workflow à l'étape 4.
- **Code** : `agents/market_data.py`, `data/`.

### Agent 3 — Macroeconomic Research Agent
- **Rôle** : lire le contexte macro (inflation, taux, croissance, emploi, PMI).
- **Outils** : `data.read`, `macro.*`.
- **Modèle** : `qwen3.5-pi` → `qwen3.5-2b` → `none` (lecture qualitative, schéma `MacroView`).
- **Sorties** : quadrant croissance/inflation courant, historique des régimes, synthèse des derniers niveaux et variations sur 12 mois.
- **Limites** : données synthétiques par défaut. Avec FRED, les séries sont décalées de leur délai de publication, mais **pas** des révisions (pas de vintage).
- **Code** : `agents/analysts.py::MacroAgent`, `quant/macro.py`, API `/api/macro`.

### Agent 4 — Fundamental Analyst
- **Rôle** : ratios, DCF, comparables, qualité des résultats.
- **Outils** : `data.read`, `fundamental.*`.
- **Modèle** : `qwen3.5-pi` (non utilisé : pas de commentaire LLM dans cette version).
- **Sorties** : tableau PER, EV/EBIT, ROE, D/CP, rendement FCF, valeur DCF et écart au cours, accruals, drapeau de qualité, prime vs pairs.
- **Limites** : états financiers **fictifs** ; hypothèses DCF fixes (WACC 9 %, g∞ 2 %), à ajuster.
- **Code** : `agents/analysts.py::FundamentalAgent`, `fundamental/analysis.py`, API `/api/fundamental`.

### Agent 5 — Technical Research Agent
- **Rôle** : indicateurs et états techniques, régimes de volatilité.
- **Outils** : `data.read`, `indicators.*`.
- **Modèle** : `qwen3.5-2b` (non utilisé).
- **Sorties** : RSI, MACD, %B, ATR, momentum 12-1, volatilité, position par rapport à la SMA 200 ; régimes HMM.
- **Limites** : descriptif uniquement. **Les indicateurs ne sont pas des prédictions garanties.**
- **Code** : `agents/analysts.py::TechnicalAgent`, `quant/indicators.py`, `quant/regimes.py`.

### Agent 6 — Quantitative Research Agent
- **Rôle** : formuler l'hypothèse, établir le profil statistique, backtester, faire le walk-forward, tester la significativité.
- **Outils** : `data.read`, `indicators.*`, `stats.*`, `backtest.run`, `experiments.log`.
- **Modèle** : `qwen3.5-pi` → `qwen2.5-coder-3b` → `none`. Le LLM choisit **une stratégie dans une liste fermée** (`HypothesisSpec.strategy` est un `Literal`) et rédige H1, H0 et la justification. Si l'humain impose la stratégie, aucun LLM n'est appelé.
- **Sorties** : hypothèse, profil (ADF, Hurst, Ljung-Box ou cointégration), poids, résultat de backtest, walk-forward, tests de Newey-West, bootstrap et PSR.
- **Limites** : ne peut pas inventer une stratégie hors registre ni modifier le moteur.
- **Validation** : schéma Pydantic, puis la Compliance (troncature, IC futur, plausibilité).
- **Code** : `agents/researchers.py::QuantResearchAgent`, `backtest/`, `quant/stats.py`.

### Agent 7 — Machine Learning Researcher
- **Rôle** : features, entraînement walk-forward purgé, comparaison de modèles, surapprentissage, importance, dérive.
- **Outils** : `data.read`, `ml.*`, `experiments.log`.
- **Modèle** : `qwen2.5-coder-3b` → `qwen3.5-2b` → `none` (non utilisé dans cette version).
- **Sorties** : scores par pli (train/test), AUC et IC hors échantillon, écart de surapprentissage, importance par permutation, rapport de dérive (PSI/KS), stratégie dérivée backtestée avec coûts.
- **Limites** : calcul sur CPU (MLP et LSTM petits) ; pas d'optimisation d'hyperparamètres automatique (choix prudent figé, pour limiter le data snooping).
- **Validation** : `leakage_check` sur chaque pli.
- **Code** : `agents/researchers.py::MLResearchAgent`, `ml/`, page ML Lab.

### Agent 8 — Portfolio Manager
- **Rôle** : allocation simulée et comparaison des méthodes.
- **Outils** : `data.read`, `portfolio.*`, `backtest.run`.
- **Modèle** : `qwen3.5-2b` (non utilisé).
- **Sorties** : poids, statistiques ex ante, contributions au risque, backtests ré-optimisés chaque mois, attribution.
- **Limites** : capital **virtuel** ; poids plafonnés par la limite de concentration.
- **Code** : `agents/researchers.py::PortfolioManagerAgent`, `portfolio/optimizers.py`, `paper/simulation.py`.

### Agent 9 — Risk Manager (indépendant)
- **Rôle** : mesurer le risque OOS et décider **approuvé / bloqué**.
- **Outils** : `data.read`, `risk.*`, `risk.veto`.
- **Modèle** : `ministral-3b` (LM Studio, famille Mistral, **indépendante** des modèles Qwen des autres agents) → `qwen3.5-2b` → `none`. Le LLM ne fournit qu'un avis consultatif (`RiskOpinion`).
- **Entrées** : résultat de backtest, métriques OOS, informations sur les actifs, régimes.
- **Sorties** : rapport de risque (VaR historique, paramétrique, Cornish-Fisher, ES, drawdown, Kupiec, stress, levier, concentration) et **décision** chiffrée.
- **Limites d'autonomie** : il peut bloquer ; personne d'autre que l'humain (via `config/risk_limits.yaml`) ne peut changer les seuils.
- **Validation** : la décision est une fonction pure des chiffres (`risk/limits.py::evaluate`), testée (`test_risk_veto_blocks_and_approves`). Une valeur manquante entraîne un blocage.
- **Exemple** (démo) : la paire cointégrée à pleine taille (50 % par jambe) est bloquée pour concentration ; à 60 % de levier brut (30 % par jambe), elle est approuvée.

### Agent 10 — Compliance & Audit
- **Rôle** : auditer scientifiquement chaque expérience.
- **Outils** : `data.read`, `audit.*`, `compliance.*`, `experiments.read`.
- **Modèle** : `qwen3.5-2b` (non utilisé : contrôles entièrement déterministes).
- **Sorties** : liste de contrôles (qualité, look-ahead ×2, survivant, coûts, surapprentissage, plausibilité, reproductibilité) avec gravité et détail ; liste des contrôles bloquants.
- **Limites** : un contrôle réussi n'est pas une preuve d'absence de biais (ex. biais de sélection de l'univers seulement signalé).
- **Exemple** (démo) : la stratégie piège est rejetée par 3 contrôles (troncature, IC futur = 0,69, Sharpe de 17,8 jugé invraisemblable).
- **Code** : `agents/control.py::ComplianceAgent`, `compliance/checks.py`.

## 4. Affectation des modèles (détectés le 2 novembre 2026)

| Agent | Chaîne | Pourquoi |
|---|---|---|
| orchestrator | qwen3.5-pi → qwen3.5-2b → none | meilleur raisonnement disponible en temps raisonnable (9,7 B, contexte 32k) |
| market_data, technical, compliance, portfolio | qwen3.5-2b → none | tâches courtes ; chargement rapide (2,6 Go) |
| macro, fundamental | qwen3.5-pi → qwen3.5-2b → none | synthèse de texte |
| quant | qwen3.5-pi → qwen2.5-coder-3b → none | raisonnement, puis code |
| ml | qwen2.5-coder-3b → qwen3.5-2b → none | configuration et code |
| risk | ministral-3b (LM Studio) → qwen3.5-2b → none | **indépendance** : autre famille et autre serveur |

Non affectés automatiquement : `qwen3.8` 27 B (16,5 Go, trop lourd pour 16 Go de RAM), `deepseek-r1:14b` et `gpt-oss-20b`
(marqués « à la demande »). Modifiable à chaud dans la page *Local AI Model Manager* (session) ou durablement dans `config/models.yaml`.

## 5. Ce que les agents ne peuvent pas faire

- passer un ordre réel (aucun adaptateur de courtier n'est actif ; `LiveBrokerDisabled` lève toujours une erreur) ;
- modifier une limite de risque, lever un veto ou relâcher l'arrêt d'urgence ;
- utiliser un outil hors de leur liste ;
- injecter un chiffre dans un résultat (les sorties LLM sont des choix dans une liste fermée et des textes) ;
- télécharger un modèle ou modifier Ollama, LM Studio ou pi.

## 6. Évolutions possibles (non implémentées)

- boucle « l'agent Quant propose N variantes → le walk-forward les évalue → DSR corrigé de N » ;
- agent Macro branché sur FRED ALFRED (vintages) ;
- connexion à un courtier en mode « papier » réel (API sandbox), toujours derrière une autorisation humaine explicite, des limites et l'arrêt d'urgence.
