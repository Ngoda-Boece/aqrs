# Guide d'importance et d'usage

Pour chaque outil, fonctionnalité ou modèle : **importance · fréquence · dans quelle mesure · indispensable ou
facultatif · quand l'activer · quand ne pas l'utiliser · coût de calcul · coût API · impact sur la qualité**.

## Classification

| Classe | Signification |
|---|---|
| **CRITIQUE** | indispensable au fonctionnement ou à la validité scientifique ; ne jamais désactiver |
| **IMPORTANTE** | impact significatif sur la qualité de la recherche ; à utiliser par défaut |
| **AVANCÉE** | utile pour les analyses approfondies ; à activer selon la question |
| **EXPÉRIMENTALE** | pertinence encore à démontrer ; résultats à prendre avec prudence |

Coûts de calcul mesurés sur ce PC (i7-1355U, 16 Go, sans GPU) : le jeu synthétique complet se génère en environ 2 s,
un backtest prend environ 0,3 s et un workflow complet de 15 à 35 s sans LLM. **Coût API : 0 €** pour tout, car les
modèles tournent en local. Le coût réel est le temps de calcul et la RAM (un modèle de 9 B occupe environ 6 Go).

## Tableau de synthèse

| Élément | Classe | Fréquence | Coût de calcul | Impact qualité |
|---|---|---|---|---|
| Contrôle qualité des données | CRITIQUE | à chaque chargement | < 0,1 s/actif | très fort |
| Ajustement dividendes/splits | CRITIQUE | à chaque chargement | négligeable | très fort |
| Séparation IS/OOS | CRITIQUE | chaque expérience | nul | très fort |
| Délai d'exécution ≥ 1 | CRITIQUE | toujours (imposé) | nul | très fort |
| Coûts de transaction | CRITIQUE | chaque backtest | négligeable | fort |
| Test de troncature (look-ahead) | CRITIQUE | chaque stratégie | 6 recalculs du signal (≈ 1 à 3 s) | très fort |
| Univers avec titres radiés | CRITIQUE | stratégies de sélection | nul | fort |
| Veto du Risk Manager | CRITIQUE | chaque expérience | < 1 s | fort |
| Reproductibilité (empreintes) | CRITIQUE | chaque expérience | 1 backtest | fort |
| Arrêt d'urgence | CRITIQUE | toujours disponible | nul | sécurité |
| Walk-forward | IMPORTANTE | dès qu'un paramètre est choisi | n_combinaisons × backtest (≈ 1 à 3 s) | fort |
| t de Newey-West, bootstrap, PSR | IMPORTANTE | chaque expérience | ≈ 1 s | fort |
| Deflated Sharpe Ratio | IMPORTANTE | dès qu'il y a plusieurs essais | négligeable | fort |
| Sensibilité aux coûts | IMPORTANTE | chaque stratégie | 4 backtests | moyen à fort |
| Stress tests et VaR | IMPORTANTE | chaque stratégie ou portefeuille | < 1 s (Monte Carlo ≈ 0,5 s) | moyen |
| Benchmark de signaux aléatoires | IMPORTANTE | stratégies candidates | 30 backtests (≈ 10 s) | moyen |
| Bootstrap Monte Carlo des drawdowns | IMPORTANTE | avant toute décision | ≈ 1 s | moyen |
| Suivi MLflow | IMPORTANTE | chaque expérience | ≈ 1 s | traçabilité |
| Tests de stationnarité / cointégration | IMPORTANTE | avant toute modélisation | < 1 s | fort (s'ils sont ignorés, régressions fallacieuses) |
| Optimisation de portefeuille | IMPORTANTE | mensuelle | 0,1 à 1 s par optimisation | moyen |
| Paper trading | IMPORTANTE | avant toute idée de passage au réel | variable | mécanique |
| GARCH | AVANCÉE | prévision de volatilité | ≈ 3 s | moyen |
| ARIMA | AVANCÉE | séries macro, spreads | 10 à 20 s (grille) | faible sur rendements |
| PCA / modèles factoriels | AVANCÉE | analyse de structure, attribution | < 1 s | moyen |
| HMM (régimes) | AVANCÉE | analyse par régime | lissé ≈ 5 s, filtré ≈ 1 à 2 min | moyen |
| Black-Litterman | AVANCÉE | quand on a des convictions | < 1 s | moyen |
| HRP | AVANCÉE | grands univers corrélés | < 1 s | moyen |
| Analyse fondamentale (DCF…) | AVANCÉE | sélection de titres | < 1 s | dépend des données |
| Analyse macro | AVANCÉE | allocation tactique | < 1 s | dépend des données |
| ML arbres (RF, XGB, LGBM, HistGB) | AVANCÉE | recherche de signaux non linéaires | 2 à 12 s par expérience | souvent faible (bruit) |
| MLP / LSTM | EXPÉRIMENTALE | séquences, interactions complexes | 5 à 30 s sur CPU | non démontré ici |
| Commentaires LLM | EXPÉRIMENTALE | rapports lus par un humain | 1 à 5 min par appel sur CPU | rédaction seulement |
| Choix d'hypothèse par LLM | EXPÉRIMENTALE | exploration | 1 à 3 min | faible (choix contraint) |
| K-means sur les états de marché | EXPÉRIMENTALE | exploration | < 2 s | à évaluer |

## Fiches détaillées

### Contrôle qualité des données — CRITIQUE
- **Fréquence** : à chaque nouvelle donnée, et après chaque mise à jour d'un fournisseur.
- **Dans quelle mesure** : tous les contrôles, toujours ; un score inférieur à 70 bloque.
- **Quand ne pas l'utiliser** : jamais.
- **Impact** : une barre aberrante peut créer un Sharpe imaginaire ; c'est la cause d'erreur la plus banale.

### Séparation in-sample / out-of-sample — CRITIQUE
- **Dans quelle mesure** : réserver au moins 25 à 35 % de l'historique à l'OOS (ici 4 ans sur 10), et ne **jamais** recalibrer après avoir regardé l'OOS. Si vous le faites, considérez qu'il est « consommé » et réservez une nouvelle période.
- **Erreur fréquente** : itérer jusqu'à ce que l'OOS soit bon.

### Coûts de transaction — CRITIQUE
- **Dans quelle mesure** : actions liquides 3 à 10 pb par transaction ; petites capitalisations ou crypto 10 à 50 pb ; tester ×2 systématiquement.
- **Quand ne pas les mettre à zéro** : jamais, sauf pour mesurer l'effet brut (la Compliance le signale).

### Tests anti look-ahead — CRITIQUE
- **Fréquence** : chaque nouvelle stratégie ou feature.
- **Coût** : environ six recalculs du signal ; négligeable comparé au coût d'une conclusion fausse.

### Veto du Risk Manager — CRITIQUE
- **Dans quelle mesure** : les limites par défaut sont **prudentes et génériques**. Adaptez-les à votre contexte dans `config/risk_limits.yaml` (action humaine, tracée par l'empreinte des limites journalisée au démarrage).
- **Quand assouplir** : jamais pour « faire passer » une stratégie ; seulement si la limite est inadaptée au type de stratégie (ex. concentration pour une paire neutre au marché), en le documentant.

### Walk-forward — IMPORTANTE
- **Quand** : dès qu'un paramètre est choisi à partir des données.
- **Quand ne pas l'utiliser** : stratégie sans paramètre (équipondéré).
- **Dans quelle mesure** : des grilles **petites** (moins de 10 à 20 combinaisons) ; chaque combinaison augmente le seuil du DSR.

### Significativité (Newey-West, bootstrap, PSR, DSR) — IMPORTANTE
- **Lecture** : p < 0,05 **et** DSR > 0,5 **et** IC du bootstrap ne contenant pas 0. Sinon, « non démontré ».
- **Piège** : un résultat significatif n'est pas un résultat exempt de biais (étude 6).

### Optimisation de portefeuille — IMPORTANTE
- **Fréquence** : mensuelle ou trimestrielle ; au-delà, la rotation augmente sans bénéfice.
- **Méthode par défaut** : équipondéré ou parité de risque. Sharpe maximal et Markowitz seulement avec des rendements espérés crédibles (ou via Black-Litterman).

### Stress tests et VaR — IMPORTANTE
- **Fréquence** : à chaque changement de portefeuille, et au moins une fois par mois.
- **Dans quelle mesure** : VaR + ES + au moins un scénario de crise. Ne jamais se fier à la seule VaR gaussienne ; backtester la VaR (Kupiec).

### GARCH, ARIMA, PCA, modèles factoriels — AVANCÉES
- GARCH : pour dimensionner selon la volatilité prévue ; réestimer tous les mois.
- ARIMA : plutôt pour des spreads et la macro ; peu utile sur des rendements quotidiens d'actions.
- PCA / facteurs : pour comprendre d'où vient le risque et isoler l'alpha.

### HMM et régimes — AVANCÉE
- **Règle** : versions **filtrées** uniquement dans un backtest. Le HMM lissé est réservé à la description.
- **Coût** : le filtrage réajusté est le calcul le plus long du système (1 à 2 min).

### Machine Learning — AVANCÉE / EXPÉRIMENTALE
- **Quand** : beaucoup de données, signal non linéaire plausible, validation purgée.
- **Quand ne pas l'utiliser** : historique court, peu d'actifs, cible bruitée (rendements quotidiens) : la démo montre une AUC d'environ 0,5 malgré une AUC d'entraînement de 0,9.
- **Ordre conseillé** : logistique (référence) → arbres régularisés → réseaux seulement si les arbres battent nettement la référence en OOS.

### Agents IA et LLM locaux — EXPÉRIMENTAUX
- **Rôle réel** : rédaction et choix contraints, **jamais** de calcul.
- **Quand les activer** : rapports destinés à une lecture humaine, exploration de questions ouvertes.
- **Quand les désactiver** : batchs, tests, recherche de reproductibilité stricte (`AQRS_AI_MODE=none`).
- **Coût** : 0 € d'API ; 1 à 3 min par appel avec `qwen3.5:2b`, et davantage avec `qwen3.5-pi` (9 B, environ 6 Go de RAM : à éviter quand Docker et l'interface tournent sur une machine de 16 Go).
- **Impact** : nul sur les chiffres ; positif sur la lisibilité si la sortie est relue.

### Paper trading — IMPORTANTE (avant tout passage au réel)
- **Dans quelle mesure** : au moins plusieurs mois de simulation sans incident, avec alertes et arrêt d'urgence testés.
- **Rappel** : la version actuelle ne permet aucune transaction réelle.

## Routine conseillée

| Fréquence | Action |
|---|---|
| Chaque idée | question → hypothèse → workflow complet → lecture du rapport (significativité, DSR, vetos) |
| Chaque semaine | revue de l'historique des expériences ; aucune décision sur un résultat isolé |
| Chaque mois | mise à jour des données, contrôle qualité, réoptimisation des portefeuilles, stress tests, dérive des modèles ML (PSI) |
| Chaque trimestre | revue des limites de risque ; vérification de la piste d'audit (`uv run aqrs audit-verify`) ; nouvelle période OOS réservée |
