# Les fonctionnalités d'AQRS expliquées

Chaque fonctionnalité est décrite selon la même grille : **définition · fonctionnement · utilité · problèmes résolus ·
données nécessaires · agents · résultats attendus · limites · exemple concret**.
Le statut réel (terminé, partiel, prototype, simulation) est donné dans `documentation/DEMO_REPORT.md`.

---

## A. Données

### A1. Connecteurs de données interchangeables
- **Définition** : une interface commune (`DataConnector.fetch_ohlcv`) derrière laquelle on peut brancher n'importe quelle source.
- **Fonctionnement** : chaque connecteur renvoie un DataFrame au même format (`open, high, low, close, adj_close, volume, dividend, split, source`), indexé en UTC. Quatre connecteurs existent : synthétique, Yahoo (yfinance, avec cache Parquet), FRED (export CSV public) et fichiers CSV.
- **Utilité** : changer de fournisseur sans toucher au reste du système.
- **Problèmes résolus** : formats hétérogènes, dépendance à un seul fournisseur, appels réseau répétés (cache).
- **Données** : symboles et dates ; Internet pour Yahoo et FRED.
- **Agents** : Market Data, Macro.
- **Résultats** : séries normalisées, étiquetées par source.
- **Limites** : Yahoo est gratuit, non officiel et sans titres radiés ; FRED fournit des données révisées.
- **Exemple** : `get_connector("yahoo").fetch_ohlcv(["SPY"], "2015-01-01", "2024-12-31")`.
- **Code** : `data/connectors/`.

### A2. Générateur de marché synthétique
- **Définition** : un « faux marché » reproductible dont les propriétés sont connues d'avance.
- **Fonctionnement** : régimes de Markov, facteur marché et facteurs sectoriels, paire cointégrée, actif mean-reverting, actif à tendance, dividendes, un split, un titre radié, FX, crypto 7 j/7, taux, séries macro et états financiers fictifs (graine 42 par défaut).
- **Utilité** : vérifier que chaque méthode **retrouve** ce qui a été planté, et faire fonctionner toute l'application sans Internet ni API.
- **Problèmes résolus** : impossible de savoir si une méthode « marche » sur des données réelles, puisqu'on ne connaît pas la vérité. Ici, on la connaît.
- **Agents** : tous (source par défaut).
- **Résultats** : 18 actifs sur 2015-2024 (2 609 séances ouvrées ; 3 653 jours pour la crypto).
- **Limites** : **ce ne sont pas des données réelles**. Aucune conclusion ne se transpose aux marchés.
- **Exemple** : la cointégration plantée (κ = 0,08) est retrouvée avec une demi-vie de 8,6 jours (théorie : 8,7).
- **Code** : `data/synthetic.py`.

### A3. Nettoyage et contrôle qualité
- **Définition** : vérifier qu'une série est utilisable avant toute recherche.
- **Fonctionnement** : 12 contrôles (doublons, ordre, fuseau, barres manquantes, NaN, prix ≤ 0, cohérence OHLC, volume négatif, rendements extrêmes par z-score robuste, prix figés, split non déclaré, journal des ajustements), puis un score sur 100. Le nettoyage est conservateur : tri, suppression des doublons et des lignes NaN, **jamais d'interpolation**.
- **Utilité / problèmes résolus** : une seule donnée aberrante peut fabriquer un faux signal ou un faux krach.
- **Agents** : Market Data (étape 4), Compliance (contrôle `data_quality`).
- **Résultats** : `QualityReport` par actif ; le workflow s'arrête si un rapport contient une erreur.
- **Limites** : il ne détecte pas une donnée fausse mais plausible.
- **Exemple** : un doublon injecté, un NaN et un high < close sont tous trois détectés (test `test_quality_checks_find_injected_errors`).
- **Code** : `data/validation.py`.

### A4. Ajustement dividendes et splits
- **Définition / fonctionnement** : facteur d'ajustement rétroactif (voir `MATHEMATICAL_MODELS.md` §2).
- **Utilité** : rendements totaux corrects ; pas de faux krach de −75 % le jour d'un split 4:1.
- **Données** : montants des dividendes et ratios des splits.
- **Exemple** : SYN_TECH1 perd 75 % en prix brut le jour du split, mais moins de 15 % en prix ajusté (test).
- **Code** : `data/corporate_actions.py`.

### A5. Univers point-in-time et titres radiés
- **Définition** : ne considérer à chaque date que les titres réellement cotés à cette date.
- **Fonctionnement** : les prix d'un titre radié restent NaN après sa dernière cotation ; le moteur solde la position au dernier prix ; la Compliance vérifie que les titres radiés connus font partie de l'univers.
- **Problème résolu** : le biais du survivant.
- **Exemple** : SYN_DLST (radié en 2021 après −92 %) est dans l'univers par défaut. L'exclure améliore artificiellement le CAGR d'un portefeuille équipondéré (test).
- **Code** : `data/universe.py`, `backtest/engine.py`, `compliance/checks.py::survivorship_check`.

### A6. Stockage TimescaleDB / SQLite
- **Fonctionnement** : tables `ohlcv`, `macro_series` et `paper_equity` en hypertables (chunks d'un an), plus `experiments`, `instruments`, `paper_*`, `agent_runs`. Migrations Alembic. Écriture idempotente (remplacement de la plage).
- **Utilité** : historique persistant, requêtes temporelles, traçabilité.
- **Limites** : la base SQLite (mode léger) n'a pas d'hypertables ; c'est sans importance aux volumes actuels.
- **Code** : `db/`, `data/repository.py`, `backend/migrations/`.

## B. Analyse

### B1. Indicateurs techniques
- **Définition** : RSI, MACD, bandes de Bollinger, ATR, moyennes mobiles, momentum 12-1, volatilité réalisée, OBV, z-score de volume, VWAP glissant.
- **Fonctionnement** : fonctions **causales** (une valeur en t n'utilise que des données ≤ t, ce que vérifie un test de troncature).
- **Utilité** : décrire l'état du marché et servir de features.
- **Agents** : Technical, ML.
- **Limites** : **ils ne sont pas des prédictions garanties.** Leur valeur prédictive doit être testée.
- **Exemple** : page Market Overview, « État technique » de SYN_TECH1.
- **Code** : `quant/indicators.py`.

### B2. Tests statistiques
- **Définition** : ADF, KPSS, Engle-Granger, Johansen, demi-vie, Hurst, Ljung-Box, Jarque-Bera, t de Newey-West, bootstrap du Sharpe, PSR, DSR, corrections des tests multiples.
- **Utilité** : distinguer un effet réel du hasard.
- **Agents** : Quant (étapes 6 et 8), Compliance.
- **Résultats** : statistiques, p-values, verdicts (« stationnaire », « cointégré à 5 % »…).
- **Limites** : un test significatif n'est pas un effet économique ; les tests multiples exigent des corrections.
- **Code** : `quant/stats.py`.

### B3. Modèles économétriques
- Régressions MCO/HAC et logistique, ARIMA, GARCH, PCA, modèles factoriels (séries temporelles et Fama-MacBeth), CAPM. Détails dans `MATHEMATICAL_MODELS.md`. **Code** : `quant/models.py`.

### B4. Détection de régimes
- **Définition** : identifier les états calme et stress.
- **Fonctionnement** : HMM lissé (descriptif), HMM filtré (causal, utilisable en backtest), règle de volatilité (causale), mesure de précision contre la vérité terrain synthétique.
- **Utilité** : conditionner l'analyse du risque et des stratégies au régime.
- **Résultats** (démo) : précision 94,7 % (lissé), 87,6 % (filtré), 83,1 % (règle).
- **Limites** : retard de détection en temps réel ; le modèle lissé est interdit en backtest.
- **Code** : `quant/regimes.py`.

### B5. Analyse macroéconomique
- **Fonctionnement** : quadrants croissance/inflation, score d'indicateurs avancés, corrélations macro → rendements du mois suivant, résumé des niveaux et variations sur 12 mois. Avec FRED, les séries sont décalées de leur délai de publication.
- **Agents** : Macro (lecture qualitative facultative par un LLM).
- **Limites** : séries synthétiques par défaut ; pas de gestion des vintages (révisions).
- **Code** : `quant/macro.py`, `agents/analysts.py::MacroAgent`, API `/api/macro`.

### B6. Analyse fondamentale
- **Fonctionnement** : ratios (marges, ROE, D/CP, couverture, rendement FCF, PER, EV/EBIT), DCF à deux phases avec table de sensibilité, comparables (prime vs médiane des pairs), qualité des résultats (accruals de Sloan).
- **Limites** : états financiers fictifs dans la démo ; hypothèses DCF fixes.
- **Code** : `fundamental/analysis.py`, API `/api/fundamental`.

## C. Recherche et stratégies

### C1. Workflow de recherche en 13 étapes
- **Définition** : la démarche scientifique imposée à toute recherche.
- **Fonctionnement** : graphe LangGraph de 13 nœuds (question → hypothèse → données → validation → features → modèle → walk-forward → validation OOS → backtest → coûts → risque → robustesse/conformité → rapport), avec relance d'une étape en erreur et arrêt si les données sont invalides.
- **Utilité** : rendre chaque résultat traçable, reproductible et contrôlé.
- **Agents** : Orchestrator (coordination), Market Data, Technical, Quant, Risk, Compliance.
- **Résultats** : expérience enregistrée (base + MLflow), rapports Markdown et HTML, statut `completed` / `vetoed` / `failed`.
- **Limites** : un seul type de stratégie par expérience (pas de combinaison).
- **Exemple** : `uv run aqrs research "Le momentum est-il rentable ?" --strategy ts_momentum`.
- **Code** : `research/workflow.py`.

### C2. Formulation d'hypothèses (LLM contraint)
- **Fonctionnement** : l'agent Quant propose une stratégie **choisie dans le registre**, avec H1, H0, une justification et un critère de succès (schéma `HypothesisSpec`). Sans LLM, un gabarit associe les mots-clés de la question à une stratégie.
- **Utilité** : passer d'une question en langage naturel à un test exécutable.
- **Limites** : le choix est limité au registre (c'est voulu).
- **Code** : `agents/researchers.py`, `agents/schemas.py`.

### C3. Registre de stratégies
- **Stratégies** : buy & hold, équipondéré, inverse-volatilité, momentum temporel, momentum transversal, croisement de moyennes, z-score mean reversion, RSI, pairs trading (ratio estimé sur le passé) et `lookahead_cheat` (**piège pédagogique**).
- **Fonctionnement** : chaque stratégie renvoie des poids cibles causaux et déclare une grille de paramètres pour le walk-forward.
- **Code** : `backtest/strategies.py`.

### C4. Moteur de backtest
- **Fonctionnement** : poids cibles, délai d'exécution ≥ 1 imposé, dérive des poids, rebalancement quotidien, hebdomadaire, mensuel ou trimestriel, plafond de levier, coûts, liquidation des titres radiés, benchmark, attribution par actif, séparation stricte IS/OOS.
- **Métriques** : CAGR, Sharpe, Sortino, Calmar, drawdown (et sa durée), volatilité, taux de réussite, profit factor, rotation, coût annuel, VaR, ES, asymétrie, aplatissement, bêta, alpha, ratio d'information.
- **Limites** : pas d'impact de marché non linéaire, pas de coût d'emprunt des titres vendus à découvert, exécution au cours de clôture.
- **Code** : `backtest/engine.py`, `backtest/metrics.py`.

### C5. Modèle de coûts et sensibilité
- **Fonctionnement** : commission + demi-spread + glissement fixe (+ composante proportionnelle à la volatilité) ; analyse à ×0, ×1, ×2 et ×5.
- **Exemple** (démo, `ts_momentum`, Sharpe sur toute la période) : 0,65 sans coûts → 0,56 (×1) → 0,48 (×2) → 0,22 (×5). La paire cointégrée résiste mieux : 1,65 → 1,59 → 1,52 → 1,32. Une stratégie qui ne survit pas à ×2 est fragile.
- **Code** : `backtest/engine.py::CostModel`, `walkforward.py::cost_sensitivity`.

### C6. Walk-forward
- Voir glossaire. Appliqué **uniquement à la période in-sample** dans le workflow ; DSR calculé avec le nombre réel de combinaisons. **Code** : `backtest/walkforward.py`.

### C7. Tests de robustesse
- **Fonctionnement** : sous-périodes annuelles, bootstrap Monte Carlo en blocs (distribution des rendements et drawdowns à 1 an), benchmark de signaux aléatoires de même rotation (p-value empirique), sensibilité aux coûts, relance pour la reproductibilité.
- **Utilité** : vérifier qu'un résultat ne tient pas à une année, à un paramètre ou au hasard.
- **Code** : `backtest/walkforward.py`, étape 12 du workflow.

## D. Machine Learning

### D1. Pipeline ML walk-forward
- **Fonctionnement** : environ 20 features causales, cible directionnelle à h jours alignée sur l'exécution, 5 plis chronologiques avec purge et embargo, 7 modèles (logistique, RF, HistGB, XGBoost, LightGBM, MLP, LSTM), scores train/test, importance par permutation, dérive PSI/KS, stratégie « long si p > 0,55 » backtestée avec coûts.
- **Agents** : ML Researcher.
- **Résultats** (démo, SYN_TREND, LightGBM) : AUC OOS 0,507, écart train-test 0,41 (surapprentissage signalé), Sharpe 0,34 contre 0,30 en achat-conservation.
- **Limites** : CPU uniquement ; hyperparamètres figés ; un seul actif par expérience.
- **Code** : `ml/`.

### D2. Clustering et HMM
- K-means sur les features (score de silhouette), HMM pour les régimes. **Code** : `ml/models.py::kmeans_clusters`, `quant/regimes.py`.

## E. Portefeuille et risque

### E1. Optimisation de portefeuille
- **Méthodes** : équipondéré, variance minimale, Sharpe maximal, Markowitz (λ), parité de risque, HRP, Black-Litterman (vues relatives) ; covariance de Ledoit-Wolf ; frontière efficiente ; contributions au risque ; N effectif.
- **Fonctionnement ex post** : ré-optimisation mensuelle sur les 252 jours passés, puis backtest.
- **Agents** : Portfolio Manager.
- **Limites** : rendements espérés historiques (très bruités) ; allocation simulée seulement.
- **Code** : `portfolio/optimizers.py`, page Portfolio.

### E2. Mesures de risque et stress tests
- **Fonctionnement** : VaR (historique, paramétrique, Cornish-Fisher, Monte Carlo Student), ES, drawdown, bêta, corrélations, VaR glissante et test de Kupiec, 4 scénarios de choc, pires séquences historiques, performance par régime.
- **Agents** : Risk Manager.
- **Code** : `risk/measures.py`, page Risk.

### E3. Veto du Risk Manager
- **Fonctionnement** : comparaison chiffrée aux 9 limites de `config/risk_limits.yaml` ; une seule limite dépassée (ou une valeur manquante) suffit à bloquer.
- **Utilité** : empêcher qu'une stratégie séduisante mais dangereuse soit retenue.
- **Exemple** (démo) : `mean_reversion_z` est bloquée (drawdown 34 %, rotation 58 ×/an, Sharpe OOS −0,88) ; la paire pleine taille est bloquée (50 % par jambe > 35 %).
- **Code** : `risk/limits.py`.

### E4. Conformité et audit scientifique
- **Fonctionnement** : 8 contrôles (qualité, look-ahead par troncature, IC futur, survivant, coûts, surapprentissage, plausibilité, reproductibilité).
- **Exemple** : la stratégie piège est rejetée par 3 contrôles bloquants.
- **Code** : `compliance/checks.py`.

## F. Exécution simulée et sécurité

### F1. Paper trading
- **Fonctionnement** : comptes virtuels, ordres au marché et à cours limité, prix d'exécution réaliste (demi-spread + glissement + frais), positions, prix moyen, P&L latent, historique de la valeur du compte, alertes de drawdown, contrôles pré-négociation (montant max avec découpage, nombre d'ordres), simulation pilotée par une allocation mensuelle, terminal manuel.
- **Limites** : pas de file d'ordres réelle ; prix de clôture synthétiques. **Aucune transaction réelle.**
- **Exemple** (démo) : compte risk parity de 1 000 000 virtuels, 2023-2024, 25 rééquilibrages, P&L simulé −31 323.
- **Code** : `paper/`, page Paper Trading.

### F2. Arrêt d'urgence (kill-switch)
- **Fonctionnement** : drapeau partagé (Redis, sinon fichier) vérifié avant chaque outil, appel LLM, étape, tâche et ordre ; bouton rouge dans la barre du haut ; seul un humain peut le relâcher.
- **Exemple** (démo) : une simulation lancée pendant l'arrêt s'interrompt le 2 janvier 2024 sans exécuter d'ordre, et un workflow est refusé.
- **Code** : `core/killswitch.py`.

### F3. Piste d'audit chaînée
- **Fonctionnement** : chaque événement (outil, appel LLM, décision de risque, ordre, arrêt) est écrit en JSONL avec le hash du précédent ; la vérification recalcule la chaîne.
- **Code** : `core/audit.py`, page Settings.

### F4. Couche IA locale
- **Fonctionnement** : registre des modèles déclarés, sonde des modèles réellement présents (Ollama, LM Studio), routeur avec chaînes de repli par agent, quarantaine, sorties JSON validées, mode `none`, suivi des jetons, de la latence et des coûts.
- **Code** : `ai/`, page Local AI Model Manager.

## G. Traçabilité et restitution

### G1. Historique des expériences
- Identifiant, question, hypothèse, données (source + empreinte), paramètres, graine, version du code, version du modèle, métriques IS/OOS, risque, conformité, étapes (agent, modèle, durée), conclusion, empreinte du résultat, run MLflow, rapport. **Code** : `research/tracker.py`, pages Experiment History et détail.

### G2. Rapports de recherche
- Markdown (versionnable) et HTML autonome avec courbes (filigrane « données synthétiques »), métriques IS/OOS, significativité, coûts, risque, stress, robustesse, conformité, conclusion, commentaire éventuel d'un LLM et tableau des agents et modèles utilisés. **Code** : `research/report.py`, dossier `reports/`.

### G3. Interface graphique
- 15 pages (Next.js, thème sombre), bandeau permanent de provenance des données, bouton d'arrêt général, mention « Live trading : off ». Voir `HOW_TO_USE_AQRS.md`.
