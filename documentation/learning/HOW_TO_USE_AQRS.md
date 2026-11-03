# Guide d'utilisation d'AQRS

Commandes PowerShell, depuis `C:\Users\HP\projects\Autonomous-Quant-Research-System`.

## 1. Installation (déjà faite sur ce PC)

Prérequis présents : Python (géré par `uv`), Node 22, Docker Desktop, Ollama et/ou LM Studio (facultatifs).

```powershell
cd backend
uv sync --python 3.12 --extra dev     # environ 2 Go dans backend\.venv (PyTorch CPU, CVXPY, LangGraph, MLflow...)
cd ..\frontend
npm install                            # dépendances de l'interface
```

## 2. Configuration

1. `copy .env.example .env` (déjà fait). Le `.env` ne contient **aucune clé** : adresses locales et mot de passe de développement de Postgres seulement. Il est exclu de Git.
2. Variables principales :

| Variable | Rôle | Défaut sans `.env` |
|---|---|---|
| `AQRS_DATABASE_URL` | base de données | SQLite `backend/var/aqrs.db` |
| `AQRS_REDIS_URL` | état partagé (arrêt d'urgence) | fichier `backend/var/state.json` |
| `AQRS_MLFLOW_URI` | serveur MLflow | SQLite locale `backend/var/mlflow.db` |
| `AQRS_AI_MODE` | `auto` (LLM locaux si présents) ou `none` (sans IA) | `auto` |
| `AQRS_ALLOW_NETWORK` | autoriser Yahoo/FRED | `true` |
| `OLLAMA_BASE_URL`, `LMSTUDIO_BASE_URL` | serveurs de modèles | ports 11434 et 1234 |

3. Fichiers de réglage dans `config/` :
   - `risk_limits.yaml` : limites du Risk Manager (à modifier vous-même ; l'empreinte des limites est journalisée au démarrage de l'API) ;
   - `models.yaml` : modèles déclarés et chaîne de modèles par agent ;
   - `agents.yaml` : outils autorisés par agent ;
   - `data_sources.yaml` : sources activées.

## 3. Démarrage

### Mode complet (Docker + API + interface)
```powershell
docker compose up -d                          # TimescaleDB (5434), Redis (6380), MLflow (5050) : environ 400 Mo
cd backend; uv run alembic upgrade head       # première fois seulement (schéma + hypertables)
uv run aqrs serve                             # API sur http://127.0.0.1:8100 (documentation : /docs)
# dans un 2e terminal :
cd frontend; npm run build; npm run start     # interface sur http://127.0.0.1:3100
```
En développement : `npm run dev` (rechargement à chaud, port 3100).

### Mode léger (sans Docker)
Renommez temporairement `.env` (ou videz `AQRS_DATABASE_URL`, `AQRS_REDIS_URL` et `AQRS_MLFLOW_URI`) : tout fonctionne alors avec SQLite et des fichiers locaux.

### Arrêt
`Ctrl+C` dans les terminaux, puis `docker compose stop` (les données restent dans les volumes Docker `aqrs_*`).

## 4. Connexion des IA locales

```powershell
cd backend; uv run aqrs models probe
```
Cette commande affiche les serveurs joignables, les modèles présents et les modèles présents mais non déclarés. **Aucun modèle n'est téléchargé.**

- Ajouter un modèle : déclarez-le dans `config/models.yaml` (`provider`, `name` exact, `capabilities`, `ram_gb`).
- Tester un modèle : page *Local AI Model Manager* → « Tester ».
- Mémoire : sur ce PC (16 Go), évitez de charger `qwen3.5-pi` (environ 6 Go) quand Docker et l'interface tournent et qu'il reste moins de 7 Go libres. `qwen3.5:2b` répond en 1 à 2 min.
- **Pi** n'est pas un modèle : c'est votre agent de code, qui utilise Ollama. AQRS parle directement à Ollama.
- Mode sans IA : `AQRS_AI_MODE=none`. Tout fonctionne ; hypothèses et commentaires viennent de gabarits.

## 5. Choisir les modèles des agents

- **À chaud** : page *Local AI Model Manager* → tableau « Affectation » → saisir `qwen3.5-2b, none` → OK (valable pour la session de l'API).
- **Durablement** : `config/models.yaml`, section `agents`.
- Le maillon `none` est ajouté automatiquement en fin de chaîne.
- Conseil : donnez au Risk Manager un modèle d'une **autre famille** (ici `ministral-3b` via LM Studio) pour garder un avis indépendant.

## 6. Lancer une recherche

### Interface
*Quant Research Lab* → question (ou un bouton prédéfini) → stratégie (ou « choisie par l'agent Quant ») → date de début OOS → coûts → « Lancer le workflow ». Les 13 étapes s'allument au fur et à mesure ; à la fin, la conclusion, les vetos et les liens vers les rapports s'affichent.

### Ligne de commande
```powershell
cd backend
uv run aqrs research "La paire SYN_PAIR_A / SYN_PAIR_B est-elle cointégrée ?" --strategy pairs_trading
uv run aqrs research "Quelle stratégie exploite un actif qui revient à sa moyenne ?" --llm   # l'agent Quant choisit
uv run aqrs research "Le momentum marche-t-il sur SPY ?" --strategy ts_momentum --source yahoo  # données réelles, Internet requis
```

### API
`POST /api/research` avec `{"question": "...", "strategy": "ts_momentum", "split_date": "2021-01-01"}`, puis `GET /api/jobs/{id}`.

## 7. Créer une hypothèse

Une bonne hypothèse est **falsifiable** et chiffrée :
- ✔ « Le momentum 12-1 a un Sharpe OOS > 0 après 3 pb de coûts, avec p < 0,05. »
- ✘ « Le momentum, ça marche. »

Fixez **avant** de lancer : l'univers, la période OOS, les coûts et le critère de succès. Ne changez rien après avoir vu l'OOS (sinon, réservez une nouvelle période).

## 8. Lancer un backtest

- *Strategy Builder* : une stratégie, ses paramètres, la fréquence de rebalancement et le délai d'exécution (0 est refusé). Vous obtenez la courbe de capital, le drawdown, les métriques IS/OOS, la sensibilité aux coûts, l'attribution et les poids.
- *Backtesting Studio* : plusieurs stratégies comparées sur le même univers et les mêmes coûts (multiplicateur de coûts réglable).
- Un backtest rapide n'est **pas** une expérience enregistrée : pour la traçabilité complète, passez par le Research Lab.

## 9. Interpréter les résultats

Dans cet ordre :
1. **Statut** : `vetoed` signifie que les chiffres sont à ignorer pour la décision (lisez pourquoi) ; `failed` signifie une erreur technique (lisez `errors`).
2. **Compliance** : un contrôle bloquant invalide tout ; les avertissements appellent à la prudence.
3. **OOS uniquement** : comparez le Sharpe OOS au Sharpe IS (une forte dégradation trahit un surapprentissage).
4. **Significativité** : p de Newey-West < 0,05, DSR > 0,5, intervalle du bootstrap ne contenant pas 0.
5. **Robustesse** : sensibilité aux coûts ×2, sous-périodes, benchmark aléatoire (p empirique < 0,05), probabilité de perte à 1 an.
6. **Risque** : drawdown, VaR et ES, pire scénario de stress.
7. **Commentaire du LLM** : il est rédactionnel. En cas de désaccord avec les chiffres, **les chiffres ont raison** (exemple réel : Qwen a écrit « 25 % » de rotation au lieu de « 25 × »).

## 10. Analyser les risques

*Risk Management Center* : réglez les poids d'un portefeuille (ou utilisez les boutons « Diversifié » et « Concentré ») → « Évaluer ». Vous obtenez la décision du Risk Manager, la VaR sous quatre méthodes, l'ES, le test de Kupiec, les scénarios de stress, les pires séquences et les corrélations.

## 11. Paper trading

- *Simulation* : une méthode d'allocation, puis « Simuler 2023-2024 » (rééquilibrage mensuel, contrôles pré-négociation).
- *Terminal manuel* : ouvrir un compte de 100 000 virtuels, envoyer des ordres, avancer l'horloge (+1 jour, +1 mois).
- *Arrêt général* (bouton rouge en haut) : bloque immédiatement tous les ordres, tâches et workflows ; cliquez de nouveau pour relâcher.

## 12. Exporter les rapports

- Fichiers : `reports\EXP-....md` (Markdown), `.html` (autonome, graphiques Plotly), `_equity.csv` (rendements, valeur, benchmark).
- Interface : *Research Reports* (aperçu et liens), *Experiment History* → détail.
- MLflow : http://127.0.0.1:5050 → expérience « AQRS » (paramètres, métriques `is_*` / `oos_*`, artefacts).
- Démonstration : `demo\outputs\DEMO_RESULTS.md`, `demo_summary.json`, `manifest.json`, `charts\*.html`.

## 13. Tests

```powershell
cd backend
uv run pytest                       # 82 tests, environ 1 min 30 (SQLite temporaire, IA en mode none)
uv run pytest tests/bias            # tests anti-biais seulement
uv run ruff check aqrs tests
uv run aqrs audit-verify            # intégrité de la piste d'audit
cd ..\frontend; npx tsc --noEmit; npm run build
```

## 14. Résolution des erreurs

| Symptôme | Cause probable | Solution |
|---|---|---|
| `Bind for 0.0.0.0:5433 failed` | port pris (CareerOS) | AQRS utilise déjà 5434 ; vérifiez qu'aucun autre service n'a pris ce port |
| MLflow redémarre en boucle | mémoire (jobs MLflow 3) | déjà corrigé dans `docker-compose.yml` (`--workers 1`, jobs désactivés) |
| `'charmap' codec can't encode` | console Windows en cp1252 | corrigé (sortie forcée en UTF-8) ; sinon `chcp 65001` |
| Interface : erreur 500 / `ECONNRESET` | keep-alive de l'API trop court | lancer l'API avec `uv run aqrs serve` (keep-alive de 65 s) |
| Un appel LLM dure plus de 5 min | RAM saturée (swap) ou réflexion activée | utiliser `qwen3.5-2b` ; fermer d'autres modèles (`lms ps`, `ollama ps`) ; `think:false` est déjà envoyé |
| « Arrêt d'urgence actif » (HTTP 423) | arrêt engagé | bouton rouge, ou `uv run aqrs killswitch release` |
| Workflow `failed` « date de séparation » | split hors de la période | choisir une date entre le début et la fin des données |
| Yahoo : « aucune donnée » | symbole inconnu ou pas de réseau | vérifier le symbole (`^GSPC`, `EURUSD=X`, `BTC-USD`) et `AQRS_ALLOW_NETWORK` |
| `docker compose up` lent la première fois | téléchargement des images (Timescale 2,5 Go, MLflow 1,3 Go) | attendre (une seule fois) |
| PyPortfolioOpt HRP plante | incompatibilité SciPy 1.18 | sans effet : AQRS utilise son propre HRP |
