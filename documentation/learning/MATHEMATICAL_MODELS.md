# Modèles mathématiques utilisés dans AQRS

Pour chaque modèle : **objectif · hypothèses · formules · variables · interprétation · conditions d'utilisation ·
limites · exemple pratique · emplacement dans le code**. Les chemins sont relatifs à `backend/aqrs/`.
Les exemples chiffrés « démo » proviennent de `demo/outputs/` (données **synthétiques**, graine 42).

> Principe : chaque modèle est implémenté de façon déterministe en Python et **vérifié par un test** sur une valeur
> calculable à la main ou sur une propriété plantée volontairement dans les données synthétiques
> (`backend/tests/`). Les LLM n'exécutent jamais ces calculs.

---

## 1. Générateur de marché synthétique (verité terrain)

- **Objectif** : disposer de données dont on **connaît** les propriétés, afin de vérifier que chaque méthode les retrouve.
- **Hypothèses / construction** :
  - régime latent `S_t ∈ {0 calme, 1 stress}`, chaîne de Markov de matrice `A = [[0,985 ; 0,015], [0,04 ; 0,96]]` ;
  - facteur marché `m_t ~ N(μ_{S_t}, σ_{S_t})` avec `μ = (0,045 % ; −0,10 %)` et `σ = (0,8 % ; 2,2 %)` par jour ;
  - rendement d'une action : `r_{i,t} = d_i + β_i m_t + γ_i s_{k,t} + ε_{i,t}`, avec un bruit ε centré, × 1,6 en stress ;
  - paire cointégrée : `ln B_t = ln A_t + c + u_t`, avec `u_t = u_{t−1} − 0,08 u_{t−1} + η_t` (Ornstein-Uhlenbeck) ;
  - actif mean-reverting (OU, κ = 0,06), actif à tendance persistante (AR(1) lent, φ = 0,995) ;
  - dividendes trimestriels, un split 4:1, un titre radié après une chute de 92 %, un taux de Vasicek, une crypto 7 j/7 à queues épaisses (Student t₄).
- **Interprétation** : ce sont des données *réalistes dans leur structure*, mais **fictives**. Aucun résultat obtenu dessus n'est transposable aux marchés réels.
- **Limites** : certaines caractéristiques réelles sont absentes ou simplifiées (microstructure, saisonnalités, événements idiosyncratiques, liquidité).
- **Code** : `data/synthetic.py::generate_market`.

## 2. Ajustement des opérations sur titres

- **Objectif** : obtenir des prix dont les rendements sont des **rendements totaux** (dividendes réinvestis), sans faux saut au moment d'un split.
- **Formules** (ajustement rétroactif) : pour un événement en t, tous les prix antérieurs sont multipliés par
  `f = (1 − D_t / C_{t−1}) / k_t`, où D est le dividende et k le ratio du split ; `Adj_t = C_t × Π_{s>t} f_s`.
- **Interprétation** : le dernier prix ajusté est égal au prix brut ; le passé est « recalé ».
- **Conditions** : il faut connaître les dividendes et les splits (Yahoo les fournit ; à vérifier pour d'autres sources).
- **Exemple** (test) : cours de 100 → 100 → 98 avec un dividende de 2 le 3ᵉ jour. Le rendement ajusté du 3ᵉ jour vaut 0 : l'actionnaire n'a rien perdu.
- **Code** : `data/corporate_actions.py`.

## 3. Régression linéaire (MCO, erreurs de Newey-West)

- **Objectif** : estimer la relation linéaire entre une variable et des explicatives (bêtas, alphas, expositions).
- **Hypothèses** : `y = Xb + e`, `E[e|X] = 0`. Les erreurs peuvent être autocorrélées ou hétéroscédastiques (d'où l'estimateur HAC).
- **Formules** : `b̂ = (XᵀX)⁻¹Xᵀy`. Covariance HAC de Newey-West : `V = (XᵀX)⁻¹ S (XᵀX)⁻¹`, avec `S = Γ_0 + Σ_{j=1}^{L} (1 − j/(L+1)) (Γ_j + Γ_jᵀ)`.
- **Variables** : y = rendement de l'actif, X = rendements des facteurs, L = nombre de retards.
- **Interprétation** : les coefficients sont des sensibilités ; t = b / SE ; R² = part de variance expliquée.
- **Conditions** : variables stationnaires (rendements, pas prix).
- **Limites** : la linéarité ; la sensibilité aux valeurs extrêmes ; la colinéarité.
- **Exemple** (test) : `y = 0,0002 + 1,3 x + bruit` donne un coefficient estimé de 1,30 ± 0,05.
- **Code** : `quant/models.py::linear_regression`, `capm`, `time_series_factor_model`.

## 4. Régression logistique

- **Objectif** : modéliser une probabilité (ex. P(rendement à 5 jours > 0)).
- **Formule** : `P(y=1|x) = 1 / (1 + e^{−(b_0 + bᵀx)})`. L'estimation se fait par maximum de vraisemblance ; `e^{b_j}` est un *odds ratio*.
- **Interprétation** : un coefficient positif augmente la probabilité ; le pseudo-R² de McFadden mesure l'ajustement.
- **Limites** : frontière de décision linéaire, problèmes de calibration si les classes sont déséquilibrées.
- **Code** : `quant/models.py::logistic_regression` (statsmodels) et `ml/models.py` (modèle `logistic` régularisé, scikit-learn, référence du ML Lab).

## 5. ARIMA(p, d, q)

- **Objectif** : modéliser et prévoir une série par sa propre dynamique.
- **Formule** : `(1 − Σ φ_i L^i)(1 − L)^d x_t = c + (1 + Σ θ_j L^j) e_t`, où L est l'opérateur retard.
- **Variables** : p = ordre autorégressif, d = nombre de différenciations, q = ordre moyenne mobile.
- **Sélection** : grille p ∈ [0, 3], q ∈ [0, 3], critère AIC = `2k − 2 ln L̂` (on retient le plus petit).
- **Interprétation** : φ mesure l'inertie, θ l'effet des chocs passés ; prévision avec intervalle à 95 %.
- **Conditions** : série stationnaire après d différenciations (vérifier avec ADF/KPSS).
- **Limites** : les rendements financiers ont très peu d'autocorrélation exploitable, d'où des prévisions proches de la moyenne. L'ARIMA est surtout utile sur des spreads ou des séries macro.
- **Exemple** (test) : une série AR(1) avec φ = 0,6 est identifiée avec p ≥ 1.
- **Code** : `quant/models.py::fit_arima`.

## 6. GARCH(1,1)

- **Objectif** : modéliser la volatilité conditionnelle (regroupement des volatilités).
- **Formules** : `r_t = μ + σ_t z_t` et `σ²_t = ω + α ε²_{t−1} + β σ²_{t−1}`, avec `ω > 0`, `α, β ≥ 0`, `α + β < 1`.
  Variance de long terme `ω/(1−α−β)` ; prévision `E[σ²_{t+h}] = σ²_LR + (α+β)^h (σ²_t − σ²_LR)`.
- **Variables** : z ~ loi de Student (queues épaisses) par défaut.
- **Interprétation** : la persistance α+β proche de 1 indique des chocs de volatilité durables.
- **Conditions** : au moins 500 à 1 000 observations ; rendements multipliés par 100 pour la stabilité numérique.
- **Limites** : symétrique (pas d'effet de levier), sauts mal gérés.
- **Exemple** : sur l'indice synthétique, la persistance estimée est d'environ 0,91 et la volatilité de long terme d'environ 18 %/an. Sur une série simulée avec α+β = 0,98, l'estimation tombe à ±0,04 (test).
- **Code** : `quant/models.py::fit_garch` (bibliothèque `arch`).

## 7. Tests de stationnarité (ADF, KPSS)

- **ADF** : `Δx_t = a + b x_{t−1} + Σ_{j=1}^{p} c_j Δx_{t−j} + e_t`. H0 : b = 0 (racine unitaire). Statistique = t de b, comparée aux valeurs critiques de Dickey-Fuller (non standard). Le nombre de retards p est choisi par AIC.
- **KPSS** : décomposition `x_t = ξ_t + r_t + ε_t`, où r est une marche aléatoire. H0 : variance de r nulle (stationnaire). Statistique LM sur les sommes partielles des résidus.
- **Interprétation conjointe** : ADF rejette et KPSS ne rejette pas → stationnaire ; l'inverse → non stationnaire ; divergence → ambigu (tendance, mémoire longue).
- **Code** : `quant/stats.py::adf_test / kpss_test / stationarity_report`.

## 8. Cointégration (Engle-Granger, Johansen)

- **Objectif** : détecter une relation d'équilibre de long terme entre des séries non stationnaires.
- **Engle-Granger** :
  1. MCO `y_t = α + β x_t + u_t` ;
  2. test ADF sur û avec les valeurs critiques de MacKinnon (le résidu étant estimé, les seuils sont plus sévères).
- **Johansen** : VECM `Δy_t = Π y_{t−1} + Σ Γ_i Δy_{t−i} + e_t`. Le rang de Π est le nombre de relations de cointégration. Statistique de la trace `−T Σ_{i>r} ln(1 − λ̂_i)`.
- **Demi-vie** du spread : régression `Δu_t = a + b u_{t−1}`, puis `h = −ln 2 / ln(1 + b)`.
- **Exemple** (démo) : p ≈ 0 (statistique −10,2), ratio de couverture 1,003, demi-vie 8,6 jours. Le rang de Johansen est ≥ 1.
- **Limites** : rupture de la relation, choix arbitraire de la variable dépendante (Engle-Granger est asymétrique), tests multiples sur de nombreuses paires.
- **Code** : `quant/stats.py::engle_granger / johansen / half_life`.

## 9. Exposant de Hurst

- **Formule** (variance des incréments) : `Std(x_{t+τ} − x_t) ∝ τ^H`. H est la pente de `ln Std` contre `ln τ`.
- **Interprétation** : H < 0,5 indique un retour à la moyenne, H ≈ 0,5 une marche aléatoire, H > 0,5 une persistance.
- **Exemple** (test) : SYN_MEANREV donne H < 0,4 et SYN_TECH1 donne H ≈ 0,5.
- **Limites** : estimateur biaisé sur échantillon court ; sensible à la plage de τ choisie.
- **Code** : `quant/stats.py::hurst_exponent`.

## 10. PCA

- **Objectif** : réduire la dimension et extraire des facteurs statistiques.
- **Formules** : standardisation `Z = (X − μ)/σ`, corrélation `C = ZᵀZ/(T−1) = VΛVᵀ`, scores `F = ZV`.
- **Interprétation** : PC1 d'un panel d'actions est le « facteur marché » ; PC2 et PC3 opposent souvent des secteurs.
- **Exemple** (démo / test) : PC1 explique 44 % de la variance et sa corrélation avec le vrai facteur marché est de 0,87.
- **Limites** : instabilité temporelle ; directions sans interprétation économique garantie.
- **Code** : `quant/models.py::pca`.

## 11. Modèles factoriels (séries temporelles, Fama-MacBeth)

- **Séries temporelles** : `r_{i,t} = α_i + Σ β_{i,k} f_{k,t} + ε`.
- **Fama-MacBeth** : (1) à chaque date, régression transversale `r_{i,t+1} = λ_{0,t} + Σ λ_{k,t} x_{i,k,t}` ; (2) prime `λ̄_k = moyenne_t λ_{k,t}` et `t = λ̄_k / (σ(λ_k)/√T)`.
- **Interprétation** : λ_k est la rémunération moyenne d'une unité d'exposition à la caractéristique k.
- **Limites** : erreurs sur les variables (bêtas estimés), autocorrélation des primes (Newey-West conseillé).
- **Code** : `quant/models.py::time_series_factor_model / fama_macbeth`.

## 12. HMM gaussien (régimes)

- **Hypothèses** : état caché `S_t` markovien de matrice A ; observations `x_t | S_t = k ~ N(μ_k, Σ_k)`.
- **Estimation** : algorithme EM (Baum-Welch). Décodage *lissé* (Viterbi, utilise tout l'échantillon) ou *filtré* (forward : `P(S_t | x_{1:t})`).
- **Variables d'AQRS** : rendement du jour et moyenne des |rendements| sur 5 jours. Les états sont ordonnés par volatilité croissante.
- **Durée moyenne d'un état** : `1 / (1 − A_kk)` (ex. 0,985 donne 67 jours).
- **Exemple** (démo) : précision de 94,7 % en lissé et de 87,6 % en filtré causal (fenêtre de 756 jours, réajustement tous les 126 jours).
- **Limites** : nombre d'états fixé a priori, maxima locaux de l'EM, retard de détection en temps réel.
- **Code** : `quant/regimes.py` (`hmm_regimes`, `filtered_regimes`, `volatility_regime`, `regime_accuracy`).

## 13. Quadrants macro (croissance / inflation)

- **Formule** : `g_t = G_t − MA_6(G)_t`, `i_t = I_t − MA_6(I)_t`. Quadrant = (signe g, signe i) → reprise, surchauffe, stagflation, ralentissement.
- **Limites** : règle descriptive ; seuils arbitraires ; les vraies données macro sont publiées avec retard et révisées (utiliser `FredConnector.point_in_time`).
- **Code** : `quant/macro.py::macro_regime`.

## 14. Analyse fondamentale

- **Ratios** : marges (EBIT/CA), ROE = RN/CP, levier D/CP, couverture des intérêts EBIT/intérêts, FCF = CFO − capex, PER, EV/EBIT, rendement FCF.
- **DCF à deux phases** : `VE = Σ_{t=1}^{N} FCF_0 (1+g)^t / (1+WACC)^t + [FCF_N (1+g_∞) / (WACC − g_∞)] / (1+WACC)^N`. Valeur des fonds propres = VE − dette nette ; par action = ÷ nombre d'actions. Exige WACC > g_∞.
- **Comparables** : prime de la cible = multiple de la cible / médiane des pairs − 1.
- **Qualité des résultats** (Sloan) : `accruals = (RN − CFO) / actif moyen`. Signal d'alerte : accruals > 10 % ou CFO/RN < 0,8.
- **Limites** : un DCF est très sensible au WACC et à g_∞ (la valeur terminale pèse souvent plus de 60 % ; voir `dcf_sensitivity`). Les états financiers d'AQRS sont **fictifs**.
- **Code** : `fundamental/analysis.py`.

## 15. Moteur de backtest

- **Hypothèses** : poids cibles `w*_t` décidés à la clôture de t, exécutés à la clôture de t + lag (lag ≥ 1 imposé) ; dérive des poids entre deux rebalancements ; coûts linéaires ; titre radié soldé au dernier prix.
- **Formules** : `R^brut_t = w_{t}·r_t` (poids détenus en début de barre) ; dérive `w̃_{i} = w_i (1 + r_i) / (1 + R)` ; rotation `τ_t = Σ|w_new − w̃|` ; `R^net_t = R^brut_t − τ_t × c`.
- **Interprétation** : la courbe nette est celle d'un investisseur qui suit la stratégie avec les coûts modélisés.
- **Limites** : pas d'impact non linéaire, pas de contrainte de liquidité, pas de financement des positions courtes (coût d'emprunt des titres ignoré).
- **Exemple** (test) : 100 % sur un actif sans coûts donne exactement les rendements de l'actif à partir de t+2.
- **Code** : `backtest/engine.py`.

## 16. Métriques de performance

Toutes définies dans le glossaire (Sharpe, Sortino, Calmar, CAGR, drawdown, VaR, ES, taux de réussite, profit factor, rotation, alpha/bêta, ratio d'information = `moyenne(r − b) × 252 / tracking error`).
**Code** : `backtest/metrics.py`.

## 17. Tests de significativité

- **t de Newey-West** sur la moyenne des rendements : `quant/stats.py::mean_return_test`.
- **Bootstrap en blocs du Sharpe** (blocs de 20 jours, 500 à 2 000 tirages) : intervalle de confiance et P(SR > 0). Code : `bootstrap_sharpe_ci`.
- **PSR / DSR** (voir glossaire) : `probabilistic_sharpe`, `deflated_sharpe`.
- **Corrections des tests multiples** : Bonferroni `p·n`, Holm (séquentiel), Benjamini-Hochberg (contrôle du taux de fausses découvertes). Code : `correct_pvalues`.
- **Benchmark aléatoire** : on décale circulairement les poids dans le temps (même structure, aucun lien avec les prix) pour obtenir une p-value empirique. Code : `backtest/walkforward.py::random_signal_benchmark`.

## 18. Walk-forward

- **Algorithme** : pour k = 1..K, `θ_k = argmax_{θ∈Grille} SR(θ ; [t_k − T_train, t_k[)`, puis on enregistre `R(θ_k ; [t_k, t_k + T_test[)`.
- **Mesures** : Sharpe OOS concaténé, dégradation moyenne (SR train − SR test), DSR avec n = taille de la grille.
- **Code** : `backtest/walkforward.py::walk_forward`. Dans le workflow, il n'est appliqué **qu'à la période in-sample** ; les paramètres du dernier pli sont ensuite figés pour l'OOS.

## 19. Validation ML purgée

- **Découpage** : plis chronologiques ; l'entraînement s'arrête à `test_start − h − embargo` (purge des labels qui chevauchent le test + embargo).
- **Cible** : direction de `ln(P_{t+1+h} / P_{t+1})`, alignée sur l'exécution du backtest.
- **Mesures** : AUC, précision, log-loss, IC de Spearman entre probabilité et rendement réalisé ; écart AUC train − test (> 0,1 = surapprentissage signalé).
- **Code** : `ml/validation.py`, `ml/research.py`.

## 20. Modèles de Machine Learning

| Modèle | Principe | Hyperparamètres prudents dans AQRS | Code |
|---|---|---|---|
| Logistique régularisée | séparation linéaire, pénalité L2 (C = 0,1) | standardisation dans le pipeline | `ml/models.py` |
| Random Forest | moyenne de 200 arbres décorrélés (bagging) | profondeur 4, ≥ 50 obs. par feuille | idem |
| Gradient Boosting (HistGB) | arbres ajoutés séquentiellement sur les résidus | profondeur 3, taux 0,05 | idem |
| XGBoost | boosting régularisé (L2, sous-échantillonnage) | profondeur 3, min_child_weight 20 | idem |
| LightGBM | boosting par feuilles, histogrammes | 7 feuilles, ≥ 50 obs. | idem |
| MLP (PyTorch) | réseau dense 2 couches, dropout 0,2 | 30 époques, weight decay 1e-4 | `TorchMLP` |
| LSTM (PyTorch) | réseau récurrent sur des séquences de 20 jours | 16 unités, 8 époques | `TorchLSTM` |
| HMM | régimes cachés | 2 états, covariance pleine | `quant/regimes.py` |
| K-means | regroupement d'états de marché | k = 4, silhouette | `ml/models.py::kmeans_clusters` |

**Constat de la démo** : sur SYN_TREND, aucun modèle ne dépasse nettement une AUC de 0,52 hors échantillon, alors que les arbres atteignent 0,9 en entraînement. C'est la situation **normale** en prévision de rendements.

## 21. Dérive (PSI, KS)

- **PSI** : `Σ_b (a_b − e_b) ln(a_b / e_b)` sur 10 intervalles de quantiles de la référence (proportions plancher 10⁻⁴).
- **KS** : `D = sup_x |F_ref(x) − F_new(x)|`, avec sa p-value.
- **Code** : `ml/research.py::psi / drift_report`.

## 22. Optimisation de portefeuille

| Méthode | Problème | Code |
|---|---|---|
| Markowitz | `max_w μᵀw − (λ/2) wᵀΣw`, `Σw = 1`, `0 ≤ w ≤ w_max` | `portfolio/optimizers.py::markowitz` (CVXPY) |
| Variance minimale | `min wᵀΣw`, mêmes contraintes | `min_variance` (vérifiée contre PyPortfolioOpt à 10⁻⁵) |
| Sharpe maximal | changement de variable `y = w/κ` : `min yᵀΣy` s.c. `(μ − r_f)ᵀy = 1`, `y ≥ 0` | `max_sharpe` |
| Parité de risque | `min ½yᵀΣy − Σ b_i ln y_i` (Spinu), `w = y/Σy` | `risk_parity` |
| Black-Litterman | `Π = δΣw_m` ; postérieur bayésien (voir glossaire), puis Markowitz | `black_litterman` |
| HRP | distance `√((1−ρ)/2)`, liaison simple, quasi-diagonalisation, bissection récursive inverse-variance | `hrp` |

- **Estimation de Σ** : Ledoit-Wolf (shrinkage vers une cible structurée), plus stable que la covariance empirique.
- **Contributions au risque** : `RC_i = w_i (Σw)_i / σ_p`.
- **Ex ante vs ex post** : les statistiques calculées sur la fenêtre d'optimisation sont optimistes ; `rolling_optimization_weights` ré-optimise chaque mois avec les 252 jours passés uniquement.
- **Exemple** (démo, OOS 2021-2024) : Sharpe maximal ≈ 0,42 (DD −26,5 %), équipondéré 0,31, parité de risque 0,19 (volatilité 5,9 %), HRP −0,05 (volatilité 4,1 %). Les méthodes « défensives » réduisent fortement la volatilité mais aussi le rendement.

## 23. Mesures de risque

- **VaR historique / paramétrique / Cornish-Fisher / Monte Carlo (Student t, ν = 5, même covariance)** : voir glossaire.
- **Test de Kupiec (POF)** : `LR = −2 ln[(1−p)^{n−x} p^x] + 2 ln[(1−x/n)^{n−x} (x/n)^x] ~ χ²(1)`. Rejet si p < 0,05.
- **Stress tests** : chocs instantanés par classe d'actif, sous-classe et secteur ; le choc le plus spécifique s'applique. Les scénarios sont des **hypothèses illustratives** (krach 2008, mars 2020, hausse des taux 2022, krach éclair).
- **Stress historique** : pires fenêtres de 1, 5 et 21 jours ; performance par régime.
- **Code** : `risk/measures.py`.

## 24. Veto du Risk Manager

- **Règle** : la stratégie est approuvée si et seulement si chaque contrôle est respecté. Une valeur manquante entraîne un **blocage** par prudence.
- **Limites par défaut** (`config/risk_limits.yaml`) : drawdown max 25 %, VaR 95 % à 1 j de 3 %, ES 97,5 % de 4,5 %, volatilité de 30 %/an, levier brut 1,5, poids unitaire max 35 %, rotation max 25 ×/an, Sharpe OOS ≥ 0, perte de stress max 35 %.
- **Code** : `risk/limits.py::evaluate`.

## 25. Contrôles de conformité

| Contrôle | Méthode | Gravité |
|---|---|---|
| Qualité des données | score minimal 70/100 par actif | bloquant |
| Look-ahead (troncature) | signal(t) calculé avec et sans données > t, écart max ≤ 10⁻⁹ | bloquant |
| Look-ahead (IC futur) | \|corr(w_t, r_{t+lag}), corr(w_t, r_{t+lag+1})\| < 0,25 | bloquant |
| Biais du survivant | titres radiés connus inclus dans l'univers | bloquant / avertissement |
| Fuite ML | pas de chevauchement train/test, purge + embargo | bloquant |
| Coûts | coûts modélisés > 0 | avertissement |
| Surapprentissage | dégradation SR IS → OOS ≤ 1 et DSR ≥ 0,5 | avertissement |
| Plausibilité | Sharpe OOS < 4 | bloquant |
| Reproductibilité | empreinte SHA-256 des rendements identique sur deux exécutions | bloquant |

**Code** : `compliance/checks.py`.

## 26. Paper trading

- **Exécution** : prix = référence × (1 ± (demi-spread + glissement)) ; frais = montant × commission.
- **Prix moyen** : moyenne pondérée lors d'un renforcement ; réinitialisé en cas de retournement de position.
- **P&L latent** : `(prix courant − prix moyen) × quantité`.
- **Contrôles pré-négociation** : montant maximal par ordre (les gros ordres sont découpés en ordres enfants), nombre d'ordres par jour, arrêt d'urgence.
- **Code** : `paper/broker.py`, `paper/simulation.py`.
