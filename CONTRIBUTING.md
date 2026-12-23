# Contributing

Thanks for your interest. Open an issue before a large change.

```bash
cd backend
uv sync --extra dev
uv run pytest            # 85 tests, about 2 minutes
uv run ruff check aqrs tests
cd ../frontend && npm ci && npx tsc --noEmit && npm run build
```

## Rules of the house

- **LLMs never compute a number.** A new agent may choose among options and write text; any figure it reports must come from tested code.
- A new statistical method comes with a test on the synthetic generator, where the ground truth is known.
- Anything simulated is labelled as simulated, in the UI and in reports.
- Each agent only gets the tools listed for it in `config/agents.yaml`.
