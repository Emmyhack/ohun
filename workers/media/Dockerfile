# Build from workers/:  docker build -f media/Dockerfile .
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app
COPY common /common
COPY media/pyproject.toml media/uv.lock ./
RUN sed -i 's|path = "../common"|path = "/common"|' pyproject.toml && uv sync --no-dev
COPY media/ohun_media ./ohun_media
ENV MEDIA_MODEL_DIR=/models HF_HOME=/models/hf
CMD ["sh", "-c", "MEDIA_WORKER_TOKEN=${MEDIA_WORKER_TOKEN:-$(cat /tokens/media)} uv run --no-dev python -m ohun_media"]
