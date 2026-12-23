<p align="right"><sub><a href="./README.fr.md">Lire en français</a></sub></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="./docs/assets/banner-dark.svg">
  <img src="./docs/assets/banner-light.svg" alt="AQRS: a quant research desk run by 10 local AI agents. The LLMs never compute a number. 85 tests." width="100%">
</picture>

<p align="center">
  <a href="https://github.com/Ngoda-Boece/aqrs/actions/workflows/ci.yml"><img src="https://github.com/Ngoda-Boece/aqrs/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <img src="https://img.shields.io/badge/python-3.12-3776ab" alt="Python 3.12">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-blue" alt="Apache-2.0"></a>
</p>

**AQRS (Autonomous Quant Research System) is a quantitative research lab run by local AI agents.** It reproduces the workflow of a research desk: data collection and validation, testable hypotheses, statistical and ML models, backtests with costs, walk-forward, portfolio optimisation, risk control, bias audit, traceable reports and paper trading. Ten agents are orchestrated by LangGraph in a 13-step workflow, on your own machine.

**The rule that shapes everything: the LLMs never compute a number.** They choose between testable options and write commentary. Every figure comes from tested code, and the whole lab runs with AI switched off (`AQRS_AI_MODE=none`).

> [!WARNING]
> No real trades. Execution is **simulated** (paper trading) and no broker adapter is active. By default every dataset is **synthetic** (seed 42) and labelled as such everywhere. Figures below are simulations, not real performance, and not investment advice.

## What it catches

From the [demo run](demo/outputs/DEMO_RESULTS.md) (synthetic data, seed 42):

| Case study | Sharpe IS | Sharpe OOS | Verdict | Blocked by |
|---|---:|---:|---|---|
| momentum | 0.63 | 0.46 | completed | |
| cointegration | 1.41 | 1.82 | completed | |
| cointegration, full size | 1.41 | 1.82 | **vetoed** | max single weight |
| mean reversion | −0.40 | −0.88 | **vetoed** | drawdown, turnover, min OOS Sharpe |
| **look-ahead trap** | 17.53 | 17.75 | **vetoed** | look-ahead truncation, future correlation, too good to be true |

The last line is the point. A strategy that peeks at tomorrow's prices shows a Sharpe of 17.75 and a 323 % CAGR. The compliance agent truncates the data, sees the result collapse, and vetoes it. The risk manager and the compliance agent hold numeric vetoes that no other agent can lift.

Other findings of the same run: on a series with known regimes, a causal HMM recovers 87.6 % of them (94.7 % for the non-causal smoothed version, which would be cheating in production); the LightGBM model is flagged as overfitting (out-of-sample AUC 0.51, train-test gap 0.41) instead of being promoted.

## See it

<table>
  <tr>
    <td width="50%"><img src="demo/outputs/screenshots/02-agents.jpg" alt="AI Agents Control Center: the 13-step LangGraph workflow and the 10 agents with their model chains and allowed tools"></td>
    <td width="50%"><img src="demo/outputs/screenshots/01-dashboard.jpg" alt="Executive dashboard of AQRS on synthetic data"></td>
  </tr>
  <tr>
    <td><img src="demo/outputs/screenshots/07-backtest.jpg" alt="Backtesting studio with costs, execution delay and strict in-sample / out-of-sample split"></td>
    <td><img src="demo/outputs/screenshots/10-risk.jpg" alt="Risk management center: VaR, expected shortfall, stress tests and the numeric veto"></td>
  </tr>
</table>

15 pages in all (Next.js), with a global kill switch. Paper trading only, stated on every page.

## Quick start

Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22 for the interface. Docker is optional.

```bash
git clone https://github.com/Ngoda-Boece/aqrs && cd aqrs/backend
uv sync --extra dev
uv run aqrs demo            # full demo in 2 to 3 minutes -> demo/outputs/
uv run aqrs serve           # API on http://127.0.0.1:8100/docs

cd ../frontend && npm ci && npm run build && npm run start   # UI on http://127.0.0.1:3100
```

Without Docker, AQRS uses SQLite and local files. With Docker, `docker compose up -d` starts TimescaleDB (port 5434), Redis (6380) and MLflow (5050); copy `.env.example` to `.env` first. Local models are picked up from Ollama or LM Studio if they run; otherwise each agent falls back down its model chain to the no-AI mode.

## How it works

```mermaid
flowchart LR
    D[Market Data] --> Q[Technical, Quant,<br/>Macro, Fundamental]
    Q --> M[ML Researcher<br/>walk-forward, purged]
    M --> P[Portfolio Manager]
    P --> R{Risk Manager<br/>numeric veto}
    R --> C{Compliance & Audit<br/>bias checks, veto}
    C --> O[Report + paper trading]
    O -.->|SHA-256 audit chain,<br/>reproducibility fingerprint| X[(Experiments<br/>DB + MLflow)]
```

| Area | Contents |
|---|---|
| Data | ground-truth synthetic generator (18 assets, 6 classes), Yahoo / FRED / CSV connectors, 12 quality checks, dividends and splits, delisted tickers |
| Quant | RSI, MACD, Bollinger, ATR…; ADF, KPSS, Engle-Granger, Johansen, Hurst, Newey-West, bootstrap, PSR, DSR; OLS, logit, ARIMA, GARCH, PCA, factor models, Fama-MacBeth; HMM |
| ML | 7 models (logistic, RF, HistGB, XGBoost, LightGBM, MLP, LSTM), purged walk-forward with embargo, importance, PSI/KS drift |
| Backtest | multi-asset, enforced execution delay, costs, rebalancing, attribution, strict IS/OOS, walk-forward, robustness |
| Portfolio | Markowitz, minimum variance, maximum Sharpe, risk parity, Black-Litterman, HRP |
| Risk | VaR (4 methods), ES, Kupiec, stress tests, numeric **veto** |
| Compliance | look-ahead (truncation + future correlation), survivorship, ML leakage, costs, overfitting, plausibility, reproducibility |
| Agents | 10 agents, LangGraph orchestrator in 13 steps, per-tool permissions, model chains with fallback |
| Local AI | Ollama + LM Studio detection, registry, router, quarantine, token and cost tracking |
| Traceability | experiments (DB + MLflow), Markdown/HTML reports, SHA-256 chained audit log, reproducibility fingerprints |

## Evidence

Measured on an i7-1355U laptop, 16 GB RAM, no usable GPU. Details in [`documentation/DEMO_REPORT.md`](documentation/DEMO_REPORT.md), which gives the status of every feature (done, partial, prototype, simulation, not implemented).

- **117 backend tests** pass (unit, anti-bias, integration: workflow, vetoes, kill switch, AI fallback, API); `ruff` reports nothing. Both run in CI.
- **Reproducible**: a second run in an isolated environment gives the same global fingerprint (`b5b3752754c8cd17`), manifests identical line by line.
- **Interface**: 15 pages visited by Playwright at 1440×900, 0 console errors, 0 HTTP errors.
- Code coverage 76 % at the time of the report, with the weak spots listed (network connectors, some ML research modules).

## Limits

- Yahoo, FRED and CSV connectors are written but were **not run against the network** during development. Synthetic data is the tested path.
- The ML results are honest and modest: the demo model barely beats chance out of sample, and the lab says so.
- Small local models (2 to 9 B parameters) write the commentary; on a 16 GB laptop they are slow. Nothing depends on them.
- The interface and documentation are in French.

## FAQ

**Can it trade real money?** No. There is no active broker adapter; execution is simulated by design.

**What do the LLMs actually do?** They choose among options that code can test and write the commentary in reports. Numbers, statistical tests and vetoes are code, and each agent only gets the tools listed for it in `config/agents.yaml`.

**Does it need a GPU or an API key?** No. Everything runs on CPU; local models are optional and the lab works with AI off.

**Why synthetic data by default?** Because a generator with known ground truth lets the tests check that a method finds what is really there, and that the compliance agent catches what should not be there.

## Documentation (French)

- [`documentation/learning/`](documentation/learning/): 8 learning documents (features, glossary, maths, agents, technologies, use cases, user guide, case studies).
- [`documentation/DEMO_REPORT.md`](documentation/DEMO_REPORT.md) · [`ARCHITECTURE.md`](documentation/ARCHITECTURE.md) · [`PROGRESS.md`](documentation/PROGRESS.md).

## License and citation

[Apache-2.0](./LICENSE). GitHub's "Cite this repository" button uses [`CITATION.cff`](./CITATION.cff).

Built by [Ngoda Boece](https://ngoda-boece.pages.dev/en/), AI & data student in Paris.
