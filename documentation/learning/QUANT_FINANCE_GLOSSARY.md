# Glossaire pédagogique de la finance quantitative

Ce glossaire accompagne AQRS. Chaque terme suit la même grille :
**1. définition simple · 2. définition mathématique · 3. formule · 4. exemple numérique · 5. importance en finance ·
6. utilisation dans AQRS · 7. quand l'utiliser · 8. limites · 9. erreurs classiques**.

Conventions : `r_t` est le rendement simple de la période t, `P_t` le prix, `N = 252` le nombre de séances par an
(365 pour la crypto), `σ` un écart-type, `μ` une moyenne. Les exemples numériques sont calculables à la main ;
les chemins de code renvoient au dossier `backend/aqrs/`.

---

## Sommaire

1. [Finance quantitative](#finance-quantitative)
2. [Rendement simple et logarithmique](#rendement-simple-et-logarithmique)
3. [Alpha](#alpha)
4. [Bêta](#bêta)
5. [Volatilité](#volatilité)
6. [Ratio de Sharpe](#ratio-de-sharpe)
7. [Ratio de Sortino](#ratio-de-sortino)
8. [Ratio de Calmar](#ratio-de-calmar)
9. [Drawdown](#drawdown)
10. [CAGR](#cagr)
11. [Value at Risk (VaR)](#value-at-risk-var)
12. [Expected Shortfall (ES)](#expected-shortfall-es)
13. [Backtesting](#backtesting)
14. [In-sample / Out-of-sample](#in-sample--out-of-sample)
15. [Walk-forward analysis](#walk-forward-analysis)
16. [Overfitting (surapprentissage)](#overfitting-surapprentissage)
17. [Data leakage (fuite de données)](#data-leakage-fuite-de-données)
18. [Look-ahead bias (biais d'anticipation)](#look-ahead-bias-biais-danticipation)
19. [Survivorship bias (biais du survivant)](#survivorship-bias-biais-du-survivant)
20. [Biais de sélection et data snooping](#biais-de-sélection-et-data-snooping)
21. [Stationnarité](#stationnarité)
22. [Cointégration](#cointégration)
23. [Mean reversion (retour à la moyenne)](#mean-reversion-retour-à-la-moyenne)
24. [Momentum](#momentum)
25. [Modèles factoriels](#modèles-factoriels)
26. [PCA (analyse en composantes principales)](#pca-analyse-en-composantes-principales)
27. [GARCH](#garch)
28. [Monte Carlo](#monte-carlo)
29. [Risk parity (parité de risque)](#risk-parity-parité-de-risque)
30. [Black-Litterman](#black-litterman)
31. [Feature engineering](#feature-engineering)
32. [Model drift (dérive de modèle)](#model-drift-dérive-de-modèle)
33. [Regime detection (détection de régimes)](#regime-detection-détection-de-régimes)
34. [Coûts de transaction, spread, slippage](#coûts-de-transaction-spread-slippage)
35. [Turnover (rotation)](#turnover-rotation)
36. [p-value et t-statistique de Newey-West](#p-value-et-t-statistique-de-newey-west)
37. [Deflated Sharpe Ratio](#deflated-sharpe-ratio)
38. [Paper trading](#paper-trading)

---

## Finance quantitative

1. **Simple** : utiliser les mathématiques, les statistiques et l'informatique pour analyser les marchés et prendre des décisions d'investissement vérifiables.
2. **Mathématique** : on modélise les prix comme des processus aléatoires, on formule des hypothèses sur leur distribution (moyenne, variance, dépendances) et on les teste sur des données.
3. **Formule** : pas de formule unique. Le schéma général est *hypothèse → modèle → estimation → test hors échantillon → décision sous contrainte de risque*.
4. **Exemple** : « les actions qui ont le plus monté sur 12 mois continuent-elles de surperformer le mois suivant ? » se teste en classant les actions, en simulant un portefeuille et en mesurant le Sharpe hors échantillon après coûts.
5. **Importance** : elle remplace les intuitions par des preuves chiffrées et rend les décisions reproductibles et auditables.
6. **Dans AQRS** : c'est l'objet même du système. Le workflow en 13 étapes (`research/workflow.py`) formalise la démarche.
7. **Quand** : chaque fois qu'une idée d'investissement peut être exprimée par une règle mesurable.
8. **Limites** : les marchés changent (non-stationnarité). Un modèle validé sur le passé peut cesser de fonctionner, et les données sont bruitées.
9. **Erreurs classiques** : confondre corrélation et causalité, tester des centaines d'idées et ne garder que la meilleure, oublier les coûts.

## Rendement simple et logarithmique

1. **Simple** : variation relative du prix sur une période.
2. **Mathématique** : rendement simple `r_t = P_t / P_{t-1} − 1` ; rendement logarithmique `ℓ_t = ln(P_t / P_{t-1})`.
3. **Formules** : `ℓ_t = ln(1 + r_t)`. Les rendements log s'additionnent dans le temps (`ℓ_{1→T} = Σ ℓ_t`), les rendements simples s'agrègent entre actifs (`r_p = Σ w_i r_i`).
4. **Exemple** : 100 → 110 donne `r = 10 %` et `ℓ = ln(1,1) = 9,53 %`.
5. **Importance** : choisir la bonne forme évite des erreurs d'agrégation.
6. **Dans AQRS** : le moteur de backtest utilise des rendements simples (agrégation d'un portefeuille) ; les tests statistiques et les features utilisent souvent des log-rendements.
7. **Quand** : simple pour un portefeuille, log pour les modèles temporels.
8. **Limites** : les deux formes sont proches pour de petites variations, mais divergent pour de grandes.
9. **Erreur classique** : faire la moyenne de rendements simples sur plusieurs périodes pour estimer une croissance (voir CAGR).

## Alpha

1. **Simple** : la partie du rendement qui ne s'explique pas par l'exposition au marché (ou à d'autres facteurs). C'est la « valeur ajoutée ».
2. **Mathématique** : constante `α` d'une régression des rendements excédentaires sur les rendements des facteurs.
3. **Formule (CAPM)** : `r_i − r_f = α + β (r_m − r_f) + ε`. Alpha annualisé = `α_quotidien × 252`.
4. **Exemple** : un fonds gagne 12 %, le marché 10 %, β = 1,1 et r_f = 2 %. L'alpha est `12 − [2 + 1,1 × (10 − 2)] = 1,2 %`.
5. **Importance** : un rendement élevé obtenu en prenant plus de risque de marché n'est pas un talent ; seul l'alpha l'est.
6. **Dans AQRS** : `quant/models.py::capm` et `backtest/metrics.py::beta_alpha` (alpha contre le benchmark). L'alpha est affiché dans les rapports (« Alpha annualisé ») avec sa t-statistique.
7. **Quand** : pour évaluer une stratégie ou un gérant contre un indice de référence.
8. **Limites** : l'alpha dépend des facteurs choisis. Un alpha « CAPM » peut n'être qu'une exposition au facteur momentum.
9. **Erreurs** : ignorer la significativité (un alpha de 3 % avec t = 0,4 ne prouve rien) ; mesurer l'alpha sur la période qui a servi à construire la stratégie.

## Bêta

1. **Simple** : sensibilité d'un actif aux mouvements du marché. Avec β = 1,5, l'actif bouge en moyenne de 1,5 % quand le marché bouge de 1 %.
2. **Mathématique** : pente de la régression de `r_i` sur `r_m`.
3. **Formule** : `β = Cov(r_i, r_m) / Var(r_m)`.
4. **Exemple** : Cov = 0,00018, Var(r_m) = 0,00012 donnent β = 1,5.
5. **Importance** : il mesure le risque systématique, celui qu'on ne peut pas diversifier.
6. **Dans AQRS** : `risk/measures.py::beta`, `backtest/metrics.py::beta_alpha`. Les actifs synthétiques ont un bêta **déclaré** (ex. SYN_UTIL1 = 0,55) que le test `test_capm_beta_matches_specification` retrouve.
7. **Quand** : couverture, construction de portefeuilles neutres au marché, attribution.
8. **Limites** : le bêta varie dans le temps et selon les régimes (il augmente souvent en crise).
9. **Erreurs** : estimer un bêta sur trop peu de données ; ignorer les décalages horaires (FX, marchés étrangers).

## Volatilité

1. **Simple** : amplitude typique des variations de prix. C'est la mesure de risque la plus courante.
2. **Mathématique** : écart-type des rendements, annualisé.
3. **Formule** : `σ_ann = σ_quotidien × √252`.
4. **Exemple** : un écart-type quotidien de 1 % donne une volatilité annuelle de `1 % × 15,87 = 15,9 %`.
5. **Importance** : base du dimensionnement des positions, de la VaR paramétrique et des ratios de performance.
6. **Dans AQRS** : `backtest/metrics.py::ann_vol`, `quant/indicators.py::realized_vol`, GARCH pour la volatilité conditionnelle, et limite `annual_volatility` du Risk Manager (30 %).
7. **Quand** : toujours, comme première mesure de risque.
8. **Limites** : elle traite hausses et baisses de la même manière et sous-estime les queues épaisses. La règle « × √252 » suppose des rendements indépendants.
9. **Erreurs** : annualiser une volatilité de rendements mensuels avec √252 au lieu de √12 ; croire qu'une volatilité basse signifie un risque faible (une stratégie de vente d'options a une volatilité faible jusqu'au krach).

## Ratio de Sharpe

1. **Simple** : rendement obtenu par unité de risque pris.
2. **Mathématique** : moyenne des rendements excédentaires divisée par leur écart-type, annualisée.
3. **Formule** : `SR = (μ − r_f) / σ × √N`.
4. **Exemple** : rendement moyen quotidien 0,04 %, écart-type 1 % et r_f = 0 donnent `SR = 0,04 × 15,87 = 0,63`.
5. **Importance** : c'est la métrique de référence pour comparer des stratégies de risques différents. Ordres de grandeur après coûts sur données journalières : 0,5 = correct, 1 = très bon, au-delà de 2 = suspect sans explication solide.
6. **Dans AQRS** : `backtest/metrics.py::sharpe`, critère du walk-forward, limite `min_oos_sharpe`. Il est accompagné d'un intervalle de confiance bootstrap (`quant/stats.py::bootstrap_sharpe_ci`), du PSR et du DSR.
7. **Quand** : comparer des stratégies ou choisir des paramètres.
8. **Limites** : il suppose implicitement des rendements à peu près normaux et pénalise la hausse comme la baisse. Il est très instable sur des échantillons courts : l'erreur-type vaut environ `√((1 + SR²/2)/T)` en unités par période.
9. **Erreurs** : annoncer un Sharpe in-sample ; comparer des Sharpe calculés à des fréquences différentes ; oublier que la Compliance AQRS considère un Sharpe OOS > 4 comme « trop beau pour être vrai ».

## Ratio de Sortino

1. **Simple** : comme le Sharpe, mais seul le risque de baisse est compté.
2. **Mathématique** : la moyenne excédentaire est divisée par la « downside deviation ».
3. **Formule** : `Sortino = (μ − MAR) / √(E[min(r − MAR, 0)²]) × √N`, où MAR est le rendement minimal acceptable (0 dans AQRS).
4. **Exemple** : rendements {+2 %, −1 %, +3 %, −2 %}, moyenne 0,5 %. Downside = `√((0 + 1 + 0 + 4)/4) % = 1,118 %`, d'où un Sortino par période de 0,447.
5. **Importance** : utile pour les stratégies asymétriques (beaucoup de petites pertes et quelques gros gains, ou l'inverse).
6. **Dans AQRS** : `backtest/metrics.py::sortino`.
7. **Quand** : en complément du Sharpe, pour les distributions asymétriques.
8. **Limites** : estimé sur peu de pertes, il est encore plus instable que le Sharpe.
9. **Erreur** : diviser par l'écart-type des seules pertes au lieu de la racine de la moyenne des carrés sous le MAR sur **tout** l'échantillon.

## Ratio de Calmar

1. **Simple** : croissance annuelle divisée par la pire perte subie.
2. **Formule** : `Calmar = CAGR / |MaxDrawdown|`.
3. **Exemple** : CAGR 8 % et drawdown max −20 % donnent un Calmar de 0,4.
4. **Importance** : il parle aux investisseurs, qui retiennent surtout la pire perte.
5. **Dans AQRS** : `backtest/metrics.py::calmar`.
6. **Quand** : pour les stratégies à fort risque de drawdown (tendance, levier).
7. **Limites** : il dépend d'un seul événement (le pire drawdown), donc de la longueur de l'historique.
8. **Erreur** : comparer des Calmar calculés sur des périodes de longueurs différentes.

## Drawdown

1. **Simple** : perte depuis le plus haut historique du portefeuille.
2. **Mathématique** : `DD_t = V_t / max_{s≤t} V_s − 1`. Le **maximum drawdown** est le minimum de `DD_t`.
3. **Exemple** : 100 → 110 → 88 → 99. Au point bas, `DD = 88/110 − 1 = −20 %`. Le test `test_max_drawdown_hand_computed` vérifie exactement ce cas.
4. **Importance** : il mesure la douleur réelle de l'investisseur et le risque d'abandon de la stratégie.
5. **Dans AQRS** : `backtest/metrics.py::drawdown / max_drawdown / max_drawdown_duration`. Limite `max_drawdown` du Risk Manager (25 %).
6. **Quand** : systématiquement, avec sa **durée** (temps passé sous l'eau).
7. **Limites** : le maximum historique sous-estime le maximum futur. Le bootstrap Monte Carlo de l'étape 12 donne une distribution des drawdowns possibles.
8. **Erreur** : croire que le pire drawdown passé est une borne.

## CAGR

1. **Simple** : taux de croissance annuel moyen composé.
2. **Formule** : `CAGR = (V_T / V_0)^(1/années) − 1`, avec `années = nombre de séances / 252`.
3. **Exemple** : +21 % en 2 ans donnent `1,21^(1/2) − 1 = 10 %` (et non 10,5 %). Le test `test_cagr_two_years` le vérifie.
4. **Importance** : c'est le rendement que l'investisseur obtient réellement sur la durée.
5. **Dans AQRS** : `backtest/metrics.py::cagr`.
6. **Limites** : il ne dit rien du chemin parcouru (volatilité, drawdowns).
7. **Erreur** : utiliser la moyenne arithmétique des rendements annuels (+50 % puis −50 % donnent une moyenne de 0 %, mais un CAGR de −13,4 %).

## Value at Risk (VaR)

1. **Simple** : perte qu'on ne dépassera pas, avec une probabilité donnée, sur un horizon donné. « VaR 95 % à 1 jour = 2 % » signifie que, 95 jours sur 100, la perte reste inférieure à 2 %.
2. **Mathématique** : quantile de la distribution des rendements, changé de signe : `VaR_α = −q_{1−α}(r)`.
3. **Formules** :
   - historique : quantile empirique des rendements passés ;
   - paramétrique (normale) : `VaR = −(μ + z_{1−α} σ)`, avec `z_{0,05} = −1,645` et `z_{0,01} = −2,326` ;
   - Cornish-Fisher : `z` corrigé de l'asymétrie S et de l'excès d'aplatissement K : `z_CF = z + (z²−1)S/6 + (z³−3z)K/24 − (2z³−5z)S²/36` ;
   - Monte Carlo : quantile de rendements simulés.
   - Horizon h : `VaR_h ≈ VaR_1 × √h` (hypothèse d'indépendance).
4. **Exemple** : μ = 0, σ = 1 %, niveau 99 %, d'où `VaR = 2,33 %`. Sur un portefeuille de 1 M€, la perte quotidienne dépasse 23 300 € environ 1 jour sur 100.
5. **Importance** : c'est la mesure réglementaire historique (Bâle) et la base des limites de risque.
6. **Dans AQRS** : `risk/measures.py` (`var_historical`, `var_parametric`, `var_monte_carlo`, `rolling_var`), limite `var_95_daily` (3 %), test de Kupiec pour vérifier qu'une VaR est bien calibrée (`var_backtest_kupiec`).
7. **Quand** : pour fixer des limites, dimensionner des positions et dialoguer avec un comité de risque.
8. **Limites** : elle ne dit **rien** sur l'ampleur des pertes au-delà du seuil. Elle n'est pas sous-additive (diversifier peut l'augmenter), et la version gaussienne sous-estime les queues épaisses.
9. **Erreurs** : calculer la VaR sur la période qui inclut le jour testé (look-ahead : AQRS décale la VaR glissante d'un jour) ; ne jamais backtester sa VaR.

## Expected Shortfall (ES)

1. **Simple** : perte moyenne **les jours où la VaR est dépassée**.
2. **Mathématique** : `ES_α = −E[r | r ≤ q_{1−α}]`.
3. **Exemple** : sur 1 000 jours, les 25 pires rendements (2,5 %) ont une moyenne de −3,4 %, donc ES 97,5 % = 3,4 %.
4. **Importance** : contrairement à la VaR, elle regarde la queue et elle est sous-additive (mesure de risque « cohérente »). Bâle III/FRTB est passé de la VaR 99 % à l'ES 97,5 %.
5. **Dans AQRS** : `backtest/metrics.py::expected_shortfall`, version Monte Carlo dans `var_monte_carlo`, limite `es_975_daily` (4,5 %).
6. **Quand** : stratégies à queues épaisses (crypto, vente d'options, levier).
7. **Limites** : elle repose sur très peu d'observations (la queue), donc l'estimation est bruitée.
8. **Erreur** : comparer une ES 97,5 % à une VaR 99 % en croyant qu'elles mesurent la même chose (elles sont souvent proches en niveau, mais pas en sens).

## Backtesting

1. **Simple** : rejouer une stratégie sur des données passées pour voir ce qu'elle aurait donné.
2. **Mathématique** : à chaque date t, les poids `w_t = f(données ≤ t)` sont appliqués aux rendements futurs `r_{t+lag+1}`, nets de coûts.
3. **Formule** : `R_t^net = Σ_i w_{i,t−1} r_{i,t} − coût_t`, où `coût_t = Σ_i |Δw_{i,t}| × taux`.
4. **Exemple** : poids de 100 % sur un actif, sans coûts. Le rendement de la stratégie est celui de l'actif décalé de 2 barres (décision en t, exécution en t+1, premier rendement gagné en t+2), comme le vérifie `test_full_allocation_reproduces_asset_returns`.
5. **Importance** : c'est le seul moyen d'évaluer une idée avant de risquer du capital. Mais un backtest n'est **pas** une preuve.
6. **Dans AQRS** : `backtest/engine.py::run_backtest` (poids cibles, dérive des poids, rebalancement, coûts, radiations, délai ≥ 1 imposé).
7. **Quand** : après avoir formulé une hypothèse, jamais pour en chercher une au hasard.
8. **Limites** : liquidité, impact de marché et changement de régime sont mal capturés. **Un backtest simulé n'est pas une performance réelle.**
9. **Erreurs** : les biais listés plus bas (look-ahead, survivant, data snooping) et l'oubli des coûts.

## In-sample / Out-of-sample

1. **Simple** : l'*in-sample* (IS) est la période utilisée pour concevoir et calibrer ; l'*out-of-sample* (OOS) est une période jamais utilisée, réservée au test.
2. **Mathématique** : partition temporelle `T_IS = [t_0, t_s[` et `T_OOS = [t_s, t_1]`.
3. **Exemple** : dans AQRS par défaut, IS = 2015-2020 et OOS = 2021-2024 (`split_date = 2021-01-01`).
4. **Importance** : la performance IS est toujours optimiste ; seule l'OOS estime honnêtement le futur.
5. **Dans AQRS** : `BacktestResult.split_metrics` sépare strictement les deux périodes (le test `test_split_metrics_are_disjoint` le vérifie) ; le walk-forward n'utilise que l'IS ; les rapports affichent les deux colonnes.
6. **Quand** : toujours.
7. **Limites** : si on regarde l'OOS puis qu'on modifie la stratégie, l'OOS devient de l'IS (« contamination »).
8. **Erreur** : itérer jusqu'à ce que l'OOS soit beau.

## Walk-forward analysis

1. **Simple** : on optimise sur une fenêtre passée, on teste sur la fenêtre suivante, puis on avance, et ainsi de suite.
2. **Mathématique** : pour chaque pli k, `θ_k = argmax_θ Sharpe(θ, train_k)`, puis on mesure `Sharpe(θ_k, test_k)`. Les rendements de test concaténés forment une série OOS.
3. **Exemple** : train de 3 ans (756 j), test d'1 an (252 j). On choisit le meilleur `lookback` parmi {126, 189, 252} sur 2015-2017, on l'applique en 2018, puis on réentraîne sur 2016-2018 et on l'applique en 2019, etc.
4. **Importance** : il simule exactement ce que ferait un chercheur qui recalibre périodiquement, et révèle l'instabilité des paramètres.
5. **Dans AQRS** : `backtest/walkforward.py::walk_forward` (étape 7, uniquement sur l'IS), `ml/validation.py::walk_forward_splits` pour le ML.
6. **Quand** : dès qu'un paramètre est choisi à partir des données.
7. **Limites** : il coûte du calcul, et les fenêtres courtes rendent le choix bruité.
8. **Erreur** : utiliser des fenêtres de test qui se chevauchent avec l'entraînement (voir fuite de données).

## Overfitting (surapprentissage)

1. **Simple** : un modèle qui a appris le bruit du passé au lieu de la structure. Il brille en entraînement et déçoit ensuite.
2. **Mathématique** : l'erreur de généralisation se décompose en biais² + variance + bruit ; un modèle trop flexible a une variance élevée.
3. **Exemple** (démo AQRS) : LightGBM sur SYN_TREND obtient une AUC d'environ 0,91 en entraînement contre 0,51 en test. L'écart de 0,41 est signalé comme surapprentissage.
4. **Importance** : c'est la cause n°1 des stratégies qui échouent en réel.
5. **Dans AQRS** : `ml/research.py` (écart AUC train − test, drapeau au-delà de 0,1), `compliance/checks.py::overfitting_check` (dégradation du Sharpe IS → OOS et DSR).
6. **Quand** : le surveiller à chaque calibration.
7. **Limites** : un faible écart ne garantit pas l'absence de surapprentissage si l'OOS a été réutilisé.
8. **Erreurs** : multiplier les features et les hyperparamètres sur un historique court ; utiliser un K-fold aléatoire sur des séries temporelles.

## Data leakage (fuite de données)

1. **Simple** : de l'information du test (ou du futur) s'infiltre dans l'entraînement.
2. **Mathématique** : la cible `y_t` dépend de `P_{t+h}`. Si l'entraînement contient des observations dont la fenêtre de cible chevauche le test, le modèle « voit » le test.
3. **Exemple** : cible sur 5 jours. La dernière observation d'entraînement au 30 juin a une cible qui court jusqu'au 7 juillet ; si le test commence le 1er juillet, il y a fuite. AQRS purge 5 jours et ajoute 5 jours d'embargo.
4. **Importance** : une fuite donne des résultats spectaculaires et totalement faux.
5. **Dans AQRS** : `ml/validation.py` (purge et embargo), `compliance/checks.py::leakage_check`, standardisation des réseaux avec les statistiques de l'entraînement uniquement (`ml/models.py`).
6. **Quand** : dans toute validation de modèle sur séries temporelles.
7. **Limites** : certaines fuites sont subtiles (données révisées, sélection de l'univers a posteriori).
8. **Erreurs** : normaliser sur tout l'échantillon avant de découper ; utiliser `train_test_split(shuffle=True)`.

## Look-ahead bias (biais d'anticipation)

1. **Simple** : utiliser dans une décision passée une information qui n'était pas encore connue.
2. **Mathématique** : le signal `s_t` dépend de données de date `> t`.
3. **Exemple** : la stratégie piège `lookahead_cheat` achète les actifs dont le rendement **réalisé après exécution** est positif. Résultat dans la démo : Sharpe d'environ 18, ce qui est impossible.
4. **Importance** : c'est le biais le plus fréquent et le plus trompeur.
5. **Dans AQRS** (trois défenses) :
   - le moteur refuse `execution_lag < 1` (`backtest/engine.py`) ;
   - le **test de troncature** (`compliance/checks.py::truncation_lookahead_test`) calcule le signal avec et sans les données futures, et toute différence en t est une preuve de look-ahead ;
   - le **test de corrélation future** mesure l'IC entre le poids en t et le rendement de t+lag et de t+lag+1 (IC honnête ≈ 0,01 à 0,05 ; triche = 0,69).
6. **Quand** : contrôle obligatoire de chaque stratégie (étape 12).
7. **Limites** : la troncature ne détecte pas une information « future » codée en dur dans les données elles-mêmes (ex. données macro révisées : utiliser `FredConnector.point_in_time`).
8. **Erreurs** : exécuter au cours de clôture qui a servi au calcul ; utiliser un HMM « lissé » (ajusté sur toute la série) pour trader.

## Survivorship bias (biais du survivant)

1. **Simple** : ne tester que les entreprises qui existent encore aujourd'hui, en oubliant celles qui ont fait faillite ou ont été radiées.
2. **Mathématique** : l'univers `U_t` utilisé à la date t devrait être l'univers connu en t ; utiliser `U_aujourd'hui` sélectionne des gagnants a posteriori.
3. **Exemple** (test AQRS `test_survivorship_bias_inflates_performance`) : un portefeuille équipondéré de 5 titres incluant SYN_DLST (radié en 2021 après une chute de 92 %) a un CAGR plus faible que le même portefeuille sans SYN_DLST. Le retirer embellit artificiellement le résultat.
4. **Importance** : il peut gonfler les rendements de 1 à 4 % par an selon les études publiées.
5. **Dans AQRS** : le jeu synthétique contient un titre radié ; `data/universe.py` fournit un univers point-in-time ; `compliance/checks.py::survivorship_check` bloque un univers qui exclut des titres radiés connus. Yahoo ne fournit pas les titres radiés, et ce point est signalé.
6. **Quand** : stratégies de sélection d'actions sur de longues périodes.
7. **Limites** : il faut une source avec l'historique des radiations (CRSP, Compustat… payants).
8. **Erreur** : utiliser la composition **actuelle** d'un indice pour un backtest sur 20 ans.

## Biais de sélection et data snooping

1. **Simple** : à force d'essayer des variantes, on finit par en trouver une qui marche par hasard.
2. **Mathématique** : sous H0 (aucun effet), parmi n essais indépendants, le Sharpe maximal attendu croît comme `σ_SR × √(2 ln n)` environ.
3. **Exemple** : 100 stratégies sans aucun pouvoir prédictif, avec des Sharpe de dispersion 0,5, donnent un meilleur Sharpe attendu d'environ 1,25, alors que la vraie valeur est nulle.
4. **Importance** : c'est la raison pour laquelle la plupart des « découvertes » de backtests ne se répliquent pas.
5. **Dans AQRS** : Deflated Sharpe Ratio dans le walk-forward, corrections de Bonferroni / Holm / Benjamini-Hochberg (`quant/stats.py::correct_pvalues`), benchmark de signaux aléatoires (`walkforward.py::random_signal_benchmark`).
6. **Quand** : dès qu'on compare plusieurs stratégies ou paramètres.
7. **Erreur** : publier le meilleur résultat d'une grille sans dire combien d'essais ont été faits. AQRS enregistre `n_combinations`.

## Stationnarité

1. **Simple** : une série est stationnaire si ses propriétés statistiques (moyenne, variance, autocorrélation) ne changent pas dans le temps.
2. **Mathématique** (stationnarité faible) : `E[x_t] = μ`, `Var(x_t) = σ²` et `Cov(x_t, x_{t−k}) = γ_k`, sans dépendance à t.
3. **Tests** :
   - **ADF** (Augmented Dickey-Fuller) : régression `Δx_t = a + b x_{t−1} + Σ c_j Δx_{t−j} + e_t`. H0 : `b = 0` (racine unitaire, non stationnaire) ;
   - **KPSS** : H0 : stationnaire.
   - AQRS combine les deux (`stationarity_report`).
4. **Exemple** : une marche aléatoire (prix) donne ADF p ≈ 0,5, donc non stationnaire ; ses rendements donnent ADF p < 0,001, donc stationnaires (test `test_adf_random_walk_vs_noise`).
5. **Importance** : la plupart des modèles statistiques (régression, ARIMA) supposent la stationnarité. Régresser deux séries non stationnaires produit des « régressions fallacieuses ».
6. **Dans AQRS** : `quant/stats.py` (`adf_test`, `kpss_test`, `stationarity_report`), étape 6 (profil statistique).
7. **Quand** : avant toute modélisation d'une série.
8. **Limites** : faible puissance sur échantillons courts ; un changement de régime peut faire passer une série stationnaire pour non stationnaire.
9. **Erreur** : modéliser des prix au lieu de rendements.

## Cointégration

1. **Simple** : deux prix peuvent errer chacun au hasard tout en restant « attachés » l'un à l'autre par une relation d'équilibre. Leur écart revient vers sa moyenne.
2. **Mathématique** : `x_t` et `y_t` sont intégrés d'ordre 1 (I(1)), mais il existe β tel que `y_t − β x_t` est stationnaire (I(0)).
3. **Tests** :
   - **Engle-Granger** : on estime `y = α + β x + e` par MCO, puis on fait un test ADF sur e, avec des valeurs critiques de MacKinnon (plus sévères que l'ADF standard) ;
   - **Johansen** : test de rang sur un VECM, adapté à plus de deux séries.
4. **Exemple** (démo AQRS) : sur SYN_PAIR_A / SYN_PAIR_B, Engle-Granger donne p ≈ 7·10⁻¹⁷, un ratio de couverture de 1,003 (vrai : 1) et une demi-vie de 8,6 jours (vraie : ln 2 / 0,08 = 8,7 jours).
5. **Importance** : c'est la base de l'arbitrage statistique (pairs trading).
6. **Dans AQRS** : `quant/stats.py::engle_granger / johansen / half_life`, stratégie `pairs_trading` (ratio estimé sur une fenêtre **passée** de 504 jours, réestimé tous les 63 jours).
7. **Quand** : actifs liés économiquement (même secteur, ETF et sous-jacent, deux cotations d'un même titre).
8. **Limites** : la relation peut se rompre (fusion, changement de modèle d'affaires). Tester beaucoup de paires sans correction produit de fausses cointégrations.
9. **Erreurs** : estimer le ratio de couverture sur tout l'historique puis le backtester (look-ahead) ; confondre corrélation et cointégration (deux séries très corrélées en rendements peuvent diverger durablement en prix).

## Mean reversion (retour à la moyenne)

1. **Simple** : tendance d'une série à revenir vers une valeur moyenne après s'en être écartée.
2. **Mathématique** : processus d'Ornstein-Uhlenbeck `dx_t = κ(μ − x_t) dt + σ dW_t` ; en discret, `x_t = φ x_{t−1} + e_t` avec `|φ| < 1`.
3. **Formule de la demi-vie** : `h = −ln 2 / ln(φ)`, ou `h = ln 2 / κ`.
4. **Exemple** : φ = 0,9 donne `h = 6,6` jours : l'écart est divisé par deux en 6,6 jours en moyenne (test `test_half_life_of_known_ar1`).
5. **Importance** : base des stratégies de retour à la moyenne et de l'arbitrage statistique.
6. **Dans AQRS** : actif synthétique SYN_MEANREV (OU), exposant de Hurst (`hurst_exponent` < 0,5), stratégies `mean_reversion_z` et `rsi_reversion`.
7. **Quand** : écarts de paires, spreads, actifs bornés. Sur des actions individuelles, l'effet de court terme est faible et rongé par les coûts.
8. **Limites** : une série peut cesser de revenir à la moyenne (changement de régime), et les pertes s'accumulent alors (« attraper un couteau qui tombe »).
9. **Erreur** : ignorer les coûts (rotation élevée). Dans la démo, `mean_reversion_z` est bloquée par le Risk Manager (drawdown 34 %, rotation 58 ×/an, Sharpe OOS de −0,88).

## Momentum

1. **Simple** : ce qui a monté tend à continuer de monter, à moyen terme.
2. **Mathématique** : autocorrélation positive des rendements sur un horizon de 3 à 12 mois.
3. **Formule du signal 12-1** : `mom_t = P_{t−21} / P_{t−252} − 1` (on saute le dernier mois, sujet au retournement de court terme).
4. **Variantes** :
   - *time-series momentum* : position = signe(mom), taille ∝ volatilité cible / volatilité de l'actif ;
   - *cross-sectional momentum* : acheter les k meilleurs classements.
5. **Exemple** : un actif à 100 il y a 12 mois et à 115 il y a 1 mois a un mom de +15 %, d'où une position acheteuse.
6. **Importance** : c'est l'une des anomalies les plus documentées (Jegadeesh-Titman 1993, Moskowitz-Ooi-Pedersen 2012).
7. **Dans AQRS** : `quant/indicators.py::momentum`, stratégies `ts_momentum` et `cs_momentum`, actif SYN_TREND (dérive persistante plantée).
8. **Limites** : krachs de momentum (retournements brutaux après les crises), rotation et coûts, effet qui s'affaiblit une fois connu.
9. **Erreur** : ne pas sauter le dernier mois ; ne pas normaliser par la volatilité (le portefeuille est alors dominé par les actifs les plus volatils).

## Modèles factoriels

1. **Simple** : expliquer les rendements de nombreux actifs par quelques facteurs communs (marché, secteur, taille, valeur…).
2. **Mathématique** :
   - **séries temporelles** : `r_{i,t} = α_i + Σ_k β_{i,k} f_{k,t} + ε_{i,t}` ;
   - **Fama-MacBeth** (transversal) : à chaque date, `r_{i,t+1} = λ_0 + Σ_k λ_k x_{i,k,t} + u`, puis on moyenne les primes `λ_k` et on calcule leur t-stat dans le temps.
3. **Exemple** : SYN_TECH1 a un bêta marché déclaré de 1,25 et un bêta secteur tech de 0,8. La régression les retrouve.
4. **Importance** : décomposition du risque, alpha « propre », construction de portefeuilles neutres.
5. **Dans AQRS** : `quant/models.py::time_series_factor_model`, `fama_macbeth`, `capm`. Facteurs synthétiques vrais disponibles (`market.factors`).
6. **Quand** : attribution de performance, contrôle des expositions, recherche d'anomalies.
7. **Limites** : choix des facteurs (le « zoo factoriel » de Cochrane compte des centaines de facteurs publiés), bêtas instables.
8. **Erreur** : interpréter un alpha factoriel sans vérifier que le modèle explique bien les rendements (R²).

## PCA (analyse en composantes principales)

1. **Simple** : trouver les quelques directions qui résument l'essentiel des mouvements communs d'un groupe d'actifs.
2. **Mathématique** : diagonalisation de la matrice de corrélation `C = V Λ Vᵀ`. Les vecteurs propres sont les « portefeuilles propres » et les valeurs propres la variance expliquée.
3. **Formule** : part de variance de la composante k = `λ_k / Σ λ_j`.
4. **Exemple** (démo) : sur 7 actions synthétiques, PC1 explique 44 % de la variance et sa série est corrélée à 0,87 avec le vrai facteur marché.
5. **Importance** : réduction de dimension, construction de facteurs statistiques, débruitage des covariances.
6. **Dans AQRS** : `quant/models.py::pca` (avec convention de signe pour rendre le résultat stable).
7. **Quand** : beaucoup d'actifs corrélés (courbes de taux, secteurs).
8. **Limites** : les composantes n'ont pas toujours de sens économique et sont instables dans le temps.
9. **Erreur** : faire une PCA sur des prix au lieu de rendements, ou sans standardiser.

## GARCH

1. **Simple** : modèle où la volatilité de demain dépend des chocs et de la volatilité d'aujourd'hui (la volatilité « s'agglutine »).
2. **Mathématique** : GARCH(1,1) : `r_t = μ + ε_t`, `ε_t = σ_t z_t`, `σ²_t = ω + α ε²_{t−1} + β σ²_{t−1}`.
3. **Formules utiles** :
   - persistance = α + β (< 1 pour la stationnarité) ;
   - variance de long terme = `ω / (1 − α − β)` ;
   - demi-vie d'un choc de volatilité = `ln 0,5 / ln(α + β)`.
4. **Exemple** : α = 0,05, β = 0,90 donnent une persistance de 0,95 et une demi-vie de 13,5 jours.
5. **Importance** : VaR conditionnelle, dimensionnement dynamique, tarification d'options.
6. **Dans AQRS** : `quant/models.py::fit_garch` (bibliothèque `arch`, loi de Student par défaut). Le test `test_garch_recovers_persistence` vérifie que la persistance simulée de 0,98 est retrouvée.
7. **Quand** : prévision de volatilité à court terme.
8. **Limites** : effet de levier (asymétrie) absent du GARCH simple (utiliser EGARCH ou GJR) ; mauvais comportement lors de sauts.
9. **Erreur** : estimer sur des rendements en décimales (problèmes numériques). AQRS multiplie par 100.

## Monte Carlo

1. **Simple** : simuler des milliers de scénarios aléatoires pour estimer une distribution de résultats.
2. **Mathématique** : estimateur `E[g(X)] ≈ (1/n) Σ g(X_i)`, d'erreur-type `σ_g / √n`.
3. **Exemple** : 20 000 scénarios de rendements à 1 jour d'un portefeuille. Le 200ᵉ pire scénario donne la VaR 99 %.
4. **Importance** : il traite des problèmes sans formule fermée (portefeuilles non linéaires, chemins, drawdowns).
5. **Dans AQRS** : `risk/measures.py::var_monte_carlo` (normale ou Student-t de même covariance), `backtest/walkforward.py::monte_carlo_bootstrap` (bootstrap **en blocs** des rendements : distribution des rendements et des drawdowns à 1 an).
6. **Quand** : risque de queue, horizon long, incertitude sur les résultats d'un backtest.
7. **Limites** : « garbage in, garbage out ». La simulation ne contient que les hypothèses du modèle (le bootstrap ne crée pas de crise jamais vue).
8. **Erreur** : bootstrap simple (tirage jour par jour), qui détruit l'autocorrélation et le regroupement de volatilité. AQRS utilise des blocs de 20 jours.

## Risk parity (parité de risque)

1. **Simple** : répartir le **risque**, et non le capital, de façon égale entre les actifs.
2. **Mathématique** : contribution au risque `RC_i = w_i (Σw)_i / σ_p`, avec `Σ_i RC_i = σ_p`. On cherche `RC_i = σ_p / n` pour tout i.
3. **Résolution** (Spinu, convexe) : `min_y ½ yᵀΣy − Σ b_i ln y_i`, puis `w = y / Σ y`.
4. **Exemple** : deux actifs non corrélés de volatilités 10 % et 20 % donnent des poids de 2/3 et 1/3 (inverse des volatilités).
5. **Importance** : les portefeuilles 60/40 sont dominés à plus de 90 % par le risque actions ; la parité de risque équilibre.
6. **Dans AQRS** : `portfolio/optimizers.py::risk_parity`. Le test `test_risk_parity_equal_contributions` vérifie des contributions égales à 10⁻⁶ près.
7. **Quand** : allocation multi-actifs de long terme.
8. **Limites** : elle surpondère les actifs peu volatils (obligations), d'où un levier souvent nécessaire pour atteindre un rendement cible, et une vulnérabilité aux hausses de taux (2022).
9. **Erreur** : confondre parité de risque et inverse-volatilité (identiques seulement sans corrélations).

## Black-Litterman

1. **Simple** : partir de l'équilibre du marché, puis y ajouter ses propres convictions de façon contrôlée.
2. **Mathématique** :
   - rendements implicites d'équilibre : `Π = δ Σ w_mkt` ;
   - vues : `P μ = Q + ε`, avec `ε ~ N(0, Ω)` ;
   - postérieur : `μ_BL = [(τΣ)⁻¹ + PᵀΩ⁻¹P]⁻¹ [(τΣ)⁻¹ Π + PᵀΩ⁻¹ Q]`.
3. **Exemple** : vue « SYN_TECH1 fera 3 %/an de plus que SYN_BANK1 ». Le rendement postérieur de TECH1 monte et celui de BANK1 baisse, proportionnellement à la confiance (Ω).
4. **Importance** : Markowitz avec des rendements estimés produit des portefeuilles extrêmes et instables ; Black-Litterman les stabilise.
5. **Dans AQRS** : `portfolio/optimizers.py::black_litterman`. Le test vérifie qu'une vue sans confiance (Ω immense) laisse l'équilibre inchangé. Page Portfolio : case « Vue Black-Litterman ».
6. **Quand** : intégrer des convictions (analyse fondamentale, macro) à une allocation.
7. **Limites** : τ et Ω sont arbitraires, et le « portefeuille de marché » est difficile à définir hors actions.
8. **Erreur** : exprimer des vues absolues trop confiantes, ce qui ramène aux défauts de Markowitz.

## Feature engineering

1. **Simple** : transformer des données brutes (prix, volumes) en variables informatives pour un modèle.
2. **Mathématique** : `X_t = φ(données ≤ t)`, où φ doit être **causale**.
3. **Exemples** (`ml/features.py`) : rendements sur 1/2/5/10/21 jours, volatilités 10/63, ratio de volatilité, RSI, MACD normalisé, %B de Bollinger, distance aux moyennes mobiles, momentum 12-1, ATR, z-score du volume, asymétrie, bêta glissant.
4. **Importance** : la qualité des features compte plus que le choix du modèle.
5. **Dans AQRS** : étape 5 du workflow et ML Lab. Le test `test_ml_features_are_causal` vérifie la causalité par troncature.
6. **Quand** : avant tout modèle ML.
7. **Limites** : plus de features signifie plus de risque de surapprentissage et de corrélations fortuites.
8. **Erreurs** : features calculées avec `center=True` (fenêtre centrée = futur), normalisation globale, usage de données révisées.

## Model drift (dérive de modèle)

1. **Simple** : le monde change et le modèle entraîné hier devient moins pertinent.
2. **Mathématique** : changement de distribution des features `P(X)` (*data drift*) ou de la relation `P(y|X)` (*concept drift*).
3. **Formule PSI** (Population Stability Index) : `PSI = Σ_b (a_b − e_b) ln(a_b / e_b)` sur des intervalles de quantiles de la distribution de référence. Seuils usuels : < 0,1 stable, 0,1 à 0,25 dérive modérée, > 0,25 dérive forte. On complète avec le test de Kolmogorov-Smirnov.
4. **Exemple** : la volatilité 63 jours d'une période calme comparée à une période de stress donne souvent un PSI > 0,25.
5. **Dans AQRS** : `ml/research.py::psi / drift_report` (première moitié vs 252 derniers jours), page ML Lab.
6. **Quand** : surveillance périodique d'un modèle en production (mensuelle, par exemple).
7. **Limites** : une dérive des features n'implique pas toujours une baisse de performance (et inversement).
8. **Erreur** : ne surveiller que la performance (signal tardif) et pas les entrées.

## Regime detection (détection de régimes)

1. **Simple** : identifier dans quel « état » se trouve le marché (calme / stress, expansion / récession).
2. **Mathématique** : HMM (modèle de Markov caché). Un état latent `S_t ∈ {0, 1}` suit une chaîne de Markov de matrice A ; les observations sont `x_t | S_t = k ~ N(μ_k, Σ_k)`. Estimation par EM (Baum-Welch), décodage par Viterbi (lissé) ou filtrage avant (causal).
3. **Exemple** (démo) : la vraie matrice de transition synthétique est [[0,985 ; 0,015], [0,04 ; 0,96]]. Le HMM lissé retrouve les régimes 94,7 % du temps, le HMM filtré (causal) 87,6 %, la règle simple de volatilité 83,1 %.
4. **Importance** : les stratégies et les risques se comportent différemment selon le régime (corrélations qui montent en crise).
5. **Dans AQRS** : `quant/regimes.py` (`hmm_regimes` lissé, `filtered_regimes` causal, `volatility_regime` règle simple, `regime_accuracy`), `quant/macro.py::macro_regime` (quadrants croissance/inflation).
6. **Quand** : allocation conditionnelle, gestion du risque, analyse de stratégies par régime.
7. **Limites** : la détection en temps réel est retardée, et le nombre d'états est arbitraire.
8. **Erreur grave** : backtester une stratégie avec des régimes **lissés** (ils utilisent le futur). C'est un look-ahead caché.

## Coûts de transaction, spread, slippage

1. **Simple** : ce que coûte réellement une transaction : frais du courtier, écart achat-vente (spread), et dérapage entre le prix attendu et le prix obtenu (slippage).
2. **Mathématique dans AQRS** : `coût = |Δw| × (commission + spread/2 + slippage + k × σ_quotidien)`, en points de base (1 pb = 0,01 %).
3. **Exemple** : rotation annuelle de 10 × le capital, avec 1 + 1 + 1 = 3 pb par transaction, coûte `10 × 0,03 % = 0,30 %` par an. Avec 58 × de rotation (mean reversion de la démo), on monte à 1,74 %/an : c'est exactement le coût annuel mesuré dans le backtest.
4. **Importance** : beaucoup de stratégies rentables « brut » sont perdantes « net ».
5. **Dans AQRS** : `backtest/engine.py::CostModel`, sensibilité aux coûts à l'étape 10 (×0, ×1, ×2, ×5), contrôle `transaction_costs` de la Compliance (un backtest sans frais est signalé).
6. **Limites** : l'impact de marché croît avec la taille (racine carrée du volume) ; le modèle linéaire d'AQRS est une approximation.
7. **Erreur** : évaluer à coût nul puis « ajouter les coûts plus tard ».

## Turnover (rotation)

1. **Simple** : quantité de portefeuille échangée sur une période.
2. **Formule** : `turnover_t = Σ_i |w_{i,t}^{cible} − w_{i,t}^{dérivé}|`, rotation annuelle = moyenne × 252.
3. **Exemple** : passer de 100 % A à 100 % B donne un turnover de 2 (vendre 1, acheter 1).
4. **Dans AQRS** : `BacktestResult.turnover`, métrique `annual_turnover`, limite `max_annual_turnover` (25 ×).
5. **Erreur** : oublier que la rotation multiplie les coûts et l'impact de marché.

## p-value et t-statistique de Newey-West

1. **Simple** : la p-value est la probabilité d'observer un résultat au moins aussi extrême **si l'hypothèse nulle était vraie**.
2. **Mathématique** : `t = μ̂ / SE(μ̂)`. Newey-West corrige l'erreur-type de l'autocorrélation et de l'hétéroscédasticité : `SE² = (1/T)[γ_0 + 2 Σ_{j=1}^{L} (1 − j/(L+1)) γ_j] / T`.
3. **Exemple** : la démo momentum donne un Sharpe OOS de 0,46 mais une p-value > 0,05, d'où la conclusion « H0 non rejetée » : on ne peut pas exclure le hasard.
4. **Dans AQRS** : `quant/stats.py::mean_return_test`, critère de la conclusion du workflow.
5. **Limites** : p < 0,05 ne prouve pas un effet économique ; après n tests, corriger (Bonferroni, BH).
6. **Erreur** : lire « p = 0,03 » comme « 97 % de chances que la stratégie marche ».

## Deflated Sharpe Ratio

1. **Simple** : probabilité que le vrai Sharpe soit positif **en tenant compte du nombre d'essais**, de l'asymétrie, de l'aplatissement et de la taille de l'échantillon.
2. **Mathématique** (Bailey et López de Prado, 2014) :
   - PSR(SR*) = `Φ[(SR − SR*) √(T−1) / √(1 − γ₃ SR + (γ₄−1)/4 SR²)]` ;
   - DSR = PSR avec `SR* = σ_SR [(1−γ) Φ⁻¹(1 − 1/n) + γ Φ⁻¹(1 − 1/(n e))]` (γ = constante d'Euler-Mascheroni).
3. **Exemple** : le même Sharpe donne un DSR plus faible si 100 combinaisons ont été testées au lieu d'une (test `test_psr_and_dsr_behave`).
4. **Dans AQRS** : `quant/stats.py::probabilistic_sharpe / deflated_sharpe`, calculés au walk-forward. La Compliance signale un DSR < 0,5.
5. **Erreur** : ne pas compter les essais « ratés ».

## Paper trading

1. **Simple** : faire tourner une stratégie avec de l'argent fictif, comme si c'était réel.
2. **Dans AQRS** : `paper/broker.py` (comptes, ordres au marché et à cours limité, demi-spread + glissement + frais, positions, P&L, alertes de drawdown) et `paper/simulation.py` (allocation mensuelle pilotée par le Portfolio Manager, contrôles pré-négociation, découpage des gros ordres, arrêt d'urgence vérifié à chaque barre).
3. **Importance** : il teste la mécanique (ordres, limites, alertes) sans risque financier.
4. **Limites** : pas de vraie liquidité ni de vraie file d'ordres. **Aucune transaction réelle n'est possible** dans cette version (`LiveBrokerDisabled` lève toujours une erreur).
