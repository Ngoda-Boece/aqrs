# Rapport d'avancement

Réalisation du 2 au 3 novembre 2026. Les phases ont été enchaînées sans pause, à la demande de l'utilisateur, avec des tests à chaque étape.

| Phase | Contenu | État | Vérification | Problèmes rencontrés et corrections |
|---|---|---|---|---|
| 1 | Inspection et architecture | ✅ | rapport d'inspection (`ARCHITECTURE.md` §1) | « Pi » est un agent, pas un modèle ; port 5433 déjà pris par CareerOS |
| 2 | Projet et infrastructure | ✅ | `uv sync` (Python 3.12, toute la pile) ; Docker : Timescale, Redis et MLflow sains ; Alembic | VectorBT incompatible avec Plotly 6 → Plotly 5.24 ; port Postgres déplacé sur 5434 ; MLflow 3 lançait ~10 processus (900 Mo) → `--workers 1` + jobs désactivés (350 Mo) ; chunks Timescale de 7 j → 1 an |
| 3 | Données et validation | ✅ | tests `test_data.py` ; aller-retour Timescale identique au bit près | dérives synthétiques irréalistes (crypto ×89) → bruit centré, dérives recalibrées ; écriture 7 s → 1,4 s (insert groupé) |
| 4 | Moteur quantitatif | ✅ | tests `test_quant.py` : cointégration, demi-vie, Hurst, PCA, HMM et bêtas retrouvés sur les données plantées | — |
| 5 | Backtesting | ✅ | tests `test_backtest_portfolio.py`, `tests/bias` | l'achat-conservation se rééquilibrait chaque jour ; le taux 10 ans était traité comme un prix ; le test d'IC futur ne voyait pas t+2 → étendu |
| 6 | Multi-agents | ✅ | workflow complet en 13 étapes ; tests d'intégration ; repli IA testé | MLflow : émoji incompatible avec la console Windows → sortie UTF-8 ; repli « fichier » refusé par MLflow 3 → SQLite ; l'étape rapport était sautée après un arrêt |
| 7 | Risque et optimisation | ✅ | contre PyPortfolioOpt (variance minimale) ; contributions de risque égales à 10⁻⁶ ; veto testé | HRP de PyPortfolioOpt incompatible avec SciPy 1.18 → tests de propriétés |
| 8 | Interface | ✅ | `tsc` et `next build` OK ; Playwright sur 15 pages : 0 erreur | 500 intermittents (keep-alive uvicorn < Node) → 65 s ; débordement mobile → `min-width: 0` ; nombres coupés → `nowrap` ; favicon |
| 9 | IA locales | 🟡 | Ollama `qwen3.5:2b` (workflow réel de 179 s), LM Studio `ministral-3b` (288 s) | `qwen3.5-pi` non exécuté : RAM libre insuffisante ; erreur d'unité de Qwen dans un avis (documentée) |
| 10 | Démo et paper trading | ✅ | `aqrs demo` ×2 : empreintes identiques | la simulation ne passait aucun ordre (NaN de `pct_change` + `dropna(axis=1)`) → corrigé + test de régression ; ordres > 250 000 rejetés → découpage ; écrêtage itératif des poids |
| 11 | Documentation pédagogique | ✅ | 8 documents + démo, architecture, avancement | chiffres revérifiés contre les résultats (correction : rotation de la mean reversion = 58 ×, pas 29 ×) |
| 12 | Tests, audit, optimisation | ✅ | 82 tests réussis (91 s), couverture 76 %, ruff 0, bandit 0 moyen/élevé ; empreinte des données inchangée après les corrections | 20 avertissements ruff corrigés (dont `zip` d'une liste décalée → `itertools.pairwise`) ; modules ML/fondamental peu couverts par les tests (exercés par la démo) |

## Corrections après revue (3 novembre 2026)

| Problème | Correction | Vérification |
|---|---|---|
| Calendriers mixtes : un prix absent le lendemain était traité comme une radiation. Avec une crypto (7 j/7) et un ETF dans le même univers, l'ETF était soldé chaque vendredi et restait à 0 sur 94 % des jours ouvrés. | `backtest/engine.py` : seule l'absence définitive de prix (plus de 7 jours avant la fin du panel) est une radiation. Un trou de cotation gèle la position, l'ordre du jour attend la prochaine cotation, et le rendement de reprise part du dernier prix connu. | 2 tests de régression (univers mixte, jour férié isolé). ETF détenu à 49,6 % en moyenne au lieu de 2,3 %. Empreinte de la démo **inchangée** (`b5b3752754c8cd17`). |
| `POST /api/system/killswitch/release` acceptait une requête « simple » venue de n'importe quel site (CSRF) : une page web pouvait relâcher l'arrêt d'urgence. | Corps JSON `{"confirm": true}` obligatoire. Middleware qui refuse (403, journalisé dans l'audit) toute requête POST/PUT/PATCH/DELETE dont l'en-tête `Origin` n'est ni dans `AQRS_CORS_ORIGINS` ni l'API elle-même. | Test de régression. Vérifié sur l'API réelle : attaque refusée (403), bouton de l'interface fonctionnel via le relais Next.js. |

Après ces corrections : 85 tests réussis, ruff 0, `tsc` 0.

## Points ouverts
Voir `DEMO_REPORT.md` §7 à §9.
