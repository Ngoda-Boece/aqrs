# Image de l'API AQRS (profil "api" du docker-compose). Non construite pendant le developpement :
# l'API tourne via uv sur l'hote. Image lourde (PyTorch CPU, environ 3 Go).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy MLFLOW_DISABLE_AGENT_HINT=1
RUN pip install --no-cache-dir uv==0.12.*
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY aqrs ./aqrs
COPY migrations ./migrations
COPY alembic.ini ./
RUN uv sync --frozen --no-dev
# config/ est monte en lecture seule sur /config (PROJECT_ROOT = / dans le conteneur)
EXPOSE 8100
CMD ["uv", "run", "--no-sync", "uvicorn", "aqrs.api.app:app", "--host", "0.0.0.0", "--port", "8100", "--timeout-keep-alive", "65"]
