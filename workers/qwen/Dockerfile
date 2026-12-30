# GPU worker for Qwen3 TTS. Build from workers/:  docker build -f qwen/Dockerfile .
# Untested until a GPU is rented (HUMAN, section 13). flash-attn is optional; the engine falls back to sdpa.
FROM nvidia/cuda:12.8.1-cudnn-runtime-ubuntu24.04
RUN apt-get update && apt-get install -y --no-install-recommends python3.12 python3.12-venv sox ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
WORKDIR /app
COPY common /common
COPY qwen/pyproject.toml qwen/uv.lock ./
RUN sed -i 's|path = "../common"|path = "/common"|' pyproject.toml && uv sync --no-dev
COPY qwen/ohun_qwen ./ohun_qwen
ENV HF_HOME=/models/hf FAKE_ENGINES=false
CMD ["sh", "-c", "WORKER_TOKEN=${WORKER_TOKEN:-$(cat /tokens/qwen)} uv run --no-dev python -m ohun_qwen"]
