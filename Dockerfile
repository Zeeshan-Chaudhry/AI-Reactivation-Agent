FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV UV_LINK_MODE=copy

WORKDIR /app

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
COPY src ./src

RUN uv sync --frozen --no-dev

ENV REACTIVATION_STATE_DIR=/app/data
ENV PORT=8000

EXPOSE 8000

CMD ["sh", "-c", "uv run uvicorn ai_reactivation_specialist.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
