# Resultats de la demonstration AQRS

> Toutes les donnees sont **SYNTHETIQUES** (graine 42). Ces chiffres illustrent les methodes et ne sont pas des performances reelles.

Empreinte globale de reproductibilite : `b5b3752754c8cd17`

## Etudes de cas (workflow complet en 13 etapes)

| Etude | Statut | Sharpe IS | Sharpe OOS | CAGR OOS | DD max OOS | Blocages |
|---|---|---:|---:|---:|---:|---|
| momentum | completed | 0.63 | 0.46 | 1.63% | -9.09% | - |
| mean_reversion | vetoed | -0.40 | -0.88 | -7.88% | -33.79% | max_drawdown, max_annual_turnover, min_oos_sharpe |
| cointegration | completed | 1.41 | 1.82 | 5.75% | -2.67% | - |
| cointegration_full_size | vetoed | 1.41 | 1.82 | 9.70% | -4.43% | max_single_weight |
| lookahead_trap | vetoed | 17.53 | 17.75 | 323.15% | -0.02% | lookahead_truncation, lookahead_future_correlation, too_good_to_be_true, max_annual_turnover |

## Allocation de portefeuille (hors echantillon 2021-2024)

| Methode | CAGR | Volatilite | Sharpe | DD max | Rotation/an |
|---|---:|---:|---:|---:|---:|
| equal_weight | 3.23% | 12.90% | 0.31 | -19.89% | 0.52 |
| min_variance | 0.18% | 4.90% | 0.06 | -6.78% | 0.45 |
| max_sharpe | 4.52% | 12.47% | 0.42 | -26.52% | 3.56 |
| risk_parity | 0.95% | 5.90% | 0.19 | -9.59% | 0.47 |
| hrp | -0.30% | 4.12% | -0.05 | -7.18% | 0.49 |

## Detection des regimes de volatilite

- HMM lisse (utilise toute la serie, non causal) : precision 94.70%
- HMM filtre (causal) : precision 87.61%
- Regle de volatilite (causale) : precision 83.07%

## Machine Learning (LightGBM, SYN_TREND, horizon 5 j)

- AUC hors echantillon 0.51, ecart train-test 0.41 (surapprentissage signale : True)
- Sharpe strategie 0.34 vs achat-conservation 0.30

## Paper trading

- Compte PA-0959354c : P&L simule -31,323 (capital virtuel 1 000 000)
- Arret d'urgence : simulation stoppee le 2024-01-02, workflow refuse : True

Duree totale : 198.6 s