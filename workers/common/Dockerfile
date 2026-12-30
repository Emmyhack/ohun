FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen
COPY . .
CMD ["sh", "-c", "WORKER_TOKEN=${WORKER_TOKEN:-$(cat /tokens/qwen)} uv run python -m ohun_worker --engine ${ENGINE:-qwen}"]
